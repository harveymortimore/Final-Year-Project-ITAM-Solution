from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import models

# Create your models here.
class AuditLog(models.Model):
    actor_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    actor_label = models.CharField(max_length=120, blank=True)
    action = models.CharField(max_length=60)
    entity_type = models.CharField(max_length=40)
    entity_id = models.CharField(max_length=60)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionDenied("AuditLog records are append-only and cannot be modified.")
        if self.actor_user and not self.actor_label:
            self.actor_label = self.actor_user.username
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("AuditLog records cannot be deleted.")

    def __str__(self):
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {self.actor_label}: {self.action} ({self.entity_type} #{self.entity_id})"