from django.db import transaction
from rest_framework.exceptions import PermissionDenied, ValidationError
from audit.models import AuditLog
from inventory.models import Asset, Custodian, LifecycleEvent


ALLOWED_TRANSITIONS = {
    (Asset.LifecycleStatus.IN_STOCK, LifecycleEvent.EventType.ALLOCATE): Asset.LifecycleStatus.DEPLOYED,
    (Asset.LifecycleStatus.IN_STOCK, LifecycleEvent.EventType.REPAIR_OUT): Asset.LifecycleStatus.IN_REPAIR,
    (Asset.LifecycleStatus.IN_STOCK, LifecycleEvent.EventType.DECOMMISSION): Asset.LifecycleStatus.DECOMMISSIONED,
    (Asset.LifecycleStatus.DEPLOYED, LifecycleEvent.EventType.TRANSFER): Asset.LifecycleStatus.DEPLOYED,
    (Asset.LifecycleStatus.DEPLOYED, LifecycleEvent.EventType.CHECK_IN): Asset.LifecycleStatus.IN_STOCK,
    (Asset.LifecycleStatus.DEPLOYED, LifecycleEvent.EventType.REPAIR_OUT): Asset.LifecycleStatus.IN_REPAIR,
    (Asset.LifecycleStatus.IN_REPAIR, LifecycleEvent.EventType.REPAIR_RETURN): Asset.LifecycleStatus.IN_STOCK,
    (Asset.LifecycleStatus.IN_REPAIR, LifecycleEvent.EventType.DECOMMISSION): Asset.LifecycleStatus.DECOMMISSIONED,
    (Asset.LifecycleStatus.IN_STOCK, LifecycleEvent.EventType.REPORT_LOST): Asset.LifecycleStatus.LOST,
    (Asset.LifecycleStatus.DEPLOYED, LifecycleEvent.EventType.REPORT_LOST): Asset.LifecycleStatus.LOST,
    (Asset.LifecycleStatus.IN_REPAIR, LifecycleEvent.EventType.REPORT_LOST): Asset.LifecycleStatus.LOST,
    (Asset.LifecycleStatus.LOST, LifecycleEvent.EventType.MARK_FOUND): Asset.LifecycleStatus.IN_STOCK,
    (Asset.LifecycleStatus.LOST, LifecycleEvent.EventType.DECOMMISSION): Asset.LifecycleStatus.DECOMMISSIONED,
    (Asset.LifecycleStatus.DECOMMISSIONED, LifecycleEvent.EventType.REINSTATE): Asset.LifecycleStatus.IN_STOCK,
}

ADMIN_ONLY_EVENTS = {LifecycleEvent.EventType.REINSTATE}
NOTES_REQUIRED_EVENTS = {
    LifecycleEvent.EventType.REPORT_LOST,
    LifecycleEvent.EventType.REINSTATE,
}


def can_record_event(asset, event_type, user):
    if event_type in ADMIN_ONLY_EVENTS and not user.is_admin:
        return False
    return (asset.lifecycle_status, event_type) in ALLOWED_TRANSITIONS

@transaction.atomic
def register_asset(*, actor_user, ip_address=None, **details):
    asset = Asset.objects.create(**details)

    LifecycleEvent.objects.create(
        asset=asset,
        event_type=LifecycleEvent.EventType.REGISTER,
        to_status=asset.lifecycle_status,
        to_site=asset.current_site,
        performed_by=actor_user,
    )
    
    AuditLog.objects.create(
        actor_user = actor_user,
        action = "ASSET_REGISTER",
        entity_type = "ASSET",
        entity_id = str(asset.pk),
        metadata = {"asset_tag": asset.asset_tag, "serial_number": asset.serial_number},
        ip_address = ip_address,
    )

    return asset

@transaction.atomic
def transition_asset(
    *,
    asset_id: int,
    event_type: str,
    actor_user,
    to_custodian=None,
    to_site=None,
    disposal_reference: str = "",
    notes: str = "",
    ip_address: str | None = None,
):
    if event_type in ADMIN_ONLY_EVENTS and not actor_user.is_admin:
        raise PermissionDenied("Only an admin can do this.")
    if event_type in NOTES_REQUIRED_EVENTS and not notes.strip():
        raise ValidationError({"notes": "Please explain what happened."})
    
    # Lock row in PostgreSQL to prevent concurrent handover race conditions
    asset = Asset.objects.select_for_update().get(pk=asset_id)

    target_status = ALLOWED_TRANSITIONS.get((asset.lifecycle_status, event_type))
    if not target_status:
        raise ValidationError(
            {"event_type": f"Cannot perform '{event_type}' when asset is '{asset.lifecycle_status}'."}
        )

    # Custody rules for ALLOCATE and TRANSFER
    if event_type in (LifecycleEvent.EventType.ALLOCATE, LifecycleEvent.EventType.TRANSFER):
        if to_custodian is None:
            raise ValidationError({"to_custodian": "A target custodian is required for allocation or transfer."})
        if to_custodian.employment_status == Custodian.EmploymentStatus.LEAVER:
            raise ValidationError({"to_custodian": "Cannot assign hardware to a custodian marked as LEAVER."})
        if (
            event_type == LifecycleEvent.EventType.TRANSFER
            and to_custodian == asset.current_custodian
            and (to_site is None or to_site == asset.current_site)
        ):
            raise ValidationError({"detail": "Transfer must change either the custodian or the site."})
    else:
        # Stock, repair, and decommissioned states revoke active personal custody
        to_custodian = None

    # Decommissioning requires a wipe/disposal certificate ref
    clean_disposal_ref = disposal_reference.strip()
    
    if target_status == Asset.LifecycleStatus.DECOMMISSIONED and not clean_disposal_ref:
        raise ValidationError(
            {"disposal_reference": "A disposal/wipe reference is required to decommission hardware."}
        )

    prev_status = asset.lifecycle_status
    prev_custodian = asset.current_custodian
    prev_site = asset.current_site

    asset.lifecycle_status = target_status
    asset.current_custodian = to_custodian

    if to_site is not None:
        asset.current_site = to_site

    if clean_disposal_ref:
        asset.disposal_reference = clean_disposal_ref

    if event_type == LifecycleEvent.EventType.REINSTATE:
        asset.disposal_reference = ""

    asset.save()

    LifecycleEvent.objects.create(
        asset=asset,
        event_type=event_type,
        from_status=prev_status,
        to_status=target_status,
        from_custodian=prev_custodian,
        to_custodian=to_custodian,
        from_site=prev_site,
        to_site=asset.current_site,
        performed_by=actor_user,
        notes=notes,
    )

    AuditLog.objects.create(
        actor_user=actor_user,
        action=f"ASSET_{event_type}",
        entity_type="ASSET",
        entity_id=str(asset.pk),
        metadata={
            "asset_tag": asset.asset_tag,
            "from_status": prev_status,
            "to_status": target_status,
            "from_custodian": prev_custodian.staff_code if prev_custodian else None,
            "to_custodian": to_custodian.staff_code if to_custodian else None,
            "disposal_reference": asset.disposal_reference or None,
        },
        ip_address=ip_address,
    )

    return asset