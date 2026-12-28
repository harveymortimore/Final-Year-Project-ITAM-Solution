from django.conf import settings
from django.db import models
from django.db.models import Q


class Site(models.Model):
    site_code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=120)
    city = models.CharField(max_length=80)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["site_code"]

    def __str__(self):
        return f"{self.site_code} - {self.name}"


class Custodian(models.Model):
    class EmploymentStatus(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        LEAVER = "LEAVER", "Leaver"

    staff_code = models.CharField(max_length=30, unique=True)
    full_name = models.CharField(max_length=120)
    work_email = models.EmailField(unique=True)
    department = models.CharField(max_length=80, blank=True)
    site = models.ForeignKey(Site, on_delete=models.PROTECT, related_name="custodians")
    employment_status = models.CharField(
        max_length=20,
        choices=EmploymentStatus.choices,
        default=EmploymentStatus.ACTIVE,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return f"{self.full_name} ({self.staff_code})"


class Asset(models.Model):
    class Category(models.TextChoices):
        LAPTOP = "LAPTOP", "Laptop"
        WORKSTATION = "WORKSTATION", "Workstation"
        SERVER = "SERVER", "Server"
        ACCESS_POINT = "ACCESS_POINT", "Access Point"
        HHT = "HHT", "Handheld Terminal"
        PAYMENT_TERMINAL = "PAYMENT_TERMINAL", "Payment Terminal"

    class LifecycleStatus(models.TextChoices):
        IN_STOCK = "IN_STOCK", "In Stock"
        DEPLOYED = "DEPLOYED", "Deployed"
        IN_REPAIR = "IN_REPAIR", "In Repair"
        DECOMMISSIONED = "DECOMMISSIONED", "Decommissioned"
        LOST = "LOST", "Lost"

    asset_tag = models.CharField(max_length=40, unique=True)
    serial_number = models.CharField(max_length=100, unique=True)
    bios_uuid = models.UUIDField(null=True, blank=True, unique=True)
    hostname = models.CharField(max_length=120, blank=True)
    category = models.CharField(max_length=30, choices=Category.choices)
    manufacturer = models.CharField(max_length=80, blank=True)
    model = models.CharField(max_length=100, blank=True)
    lifecycle_status = models.CharField(
        max_length=20,
        choices=LifecycleStatus.choices,
        default=LifecycleStatus.IN_STOCK,
    )
    current_site = models.ForeignKey(
        Site, on_delete=models.PROTECT, related_name="assets"
    )
    current_custodian = models.ForeignKey(
        Custodian,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="assets",
    )
    os_name = models.CharField(max_length=120, blank=True)
    os_build = models.CharField(max_length=60, blank=True)
    last_patch_date = models.DateField(null=True, blank=True)
    last_agent_seen_at = models.DateTimeField(null=True, blank=True)
    disposal_reference = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            # Stock or decommissioned hardware cannot hold an assigned custodian
            models.CheckConstraint(
                condition=~Q(lifecycle_status__in=["IN_STOCK", "DECOMMISSIONED"])
                | Q(current_custodian__isnull=True),
                name="chk_no_custodian_when_stock_or_decommissioned",
            ),
            
            # Decommissioning requires a disposal/wipe reference
            models.CheckConstraint(
                condition=~Q(lifecycle_status="DECOMMISSIONED")
                | ~Q(disposal_reference=""),
                name="chk_disposal_ref_required_on_decommission",
            ),
        ]

    def __str__(self):
        return f"{self.asset_tag} ({self.lifecycle_status})"


class LifecycleEvent(models.Model):
    class EventType(models.TextChoices):
        REGISTER = "REGISTER", "Register"
        ALLOCATE = "ALLOCATE", "Allocate"
        TRANSFER = "TRANSFER", "Transfer"
        CHECK_IN = "CHECK_IN", "Check In"
        REPAIR_OUT = "REPAIR_OUT", "Send to Repair"
        REPAIR_RETURN = "REPAIR_RETURN", "Return from Repair"
        DECOMMISSION = "DECOMMISSION", "Decommission"
        AGENT_AUTO_ENROLLED = "AGENT_AUTO_ENROLLED", "Agent Auto-Enrolled"
        REPORT_LOST = "REPORT_LOST", "Report Lost"
        MARK_FOUND = "MARK_FOUND", "Mark Found"
        REINSTATE = "REINSTATE", "Reinstate"

    asset = models.ForeignKey(
        Asset, on_delete=models.CASCADE, related_name="lifecycle_events"
    )
    event_type = models.CharField(max_length=30, choices=EventType.choices)
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    from_custodian = models.ForeignKey(
        Custodian,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="events_from",
    )
    to_custodian = models.ForeignKey(
        Custodian,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="events_to",
    )
    from_site = models.ForeignKey(
        Site,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="events_from",
    )
    to_site = models.ForeignKey(
        Site,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="events_to",
    )
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="lifecycle_events",
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def to_status_label(self):
        return Asset.LifecycleStatus(self.to_status).label

    def __str__(self):
        return f"{self.asset.asset_tag}: {self.event_type} -> {self.to_status}"