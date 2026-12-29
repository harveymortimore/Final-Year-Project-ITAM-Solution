from django.db import transaction

from .models import AuditLog


class AuditUpdateMixin:
    """
    Record audit logs for updates whenever a record is edited through the API
    """

    audit_entity = None  # This should be set to the model class that is being audited

    @transaction.atomic
    def perform_update(self, serializer):
        record = serializer.instance
        before = {field: str(getattr(record, field)) for field in serializer.validated_data}
        record = serializer.save()

        changes = {}
        for field, old_value in before.items():
            new_value = str(getattr(record, field))
            if old_value != new_value:
                changes[field] = {"from":  old_value, "to": new_value}

        if changes:
            AuditLog.objects.create(
                actor_user = self.request.user,
                action = f"{self.audit_entity}_UPDATE",
                entity_type = self.audit_entity, 
                entity_id = str(record.pk),
                metadata={"record": str(record), "changes": changes},
                ip_address = self.request.META.get("REMOTE_ADDR"),
            )