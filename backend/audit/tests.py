from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from inventory.models import Asset, Custodian, Site

from .models import AuditLog


class AuditUpdateTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.technician = User.objects.create_user(
            username="tech", email="tech@example.com", password="test-pass-123",
            role=User.Role.TECHNICIAN,
        )
        self.client.force_authenticate(self.technician)
        self.site = Site.objects.create(site_code="HQ", name="Head Office", city="Portsmouth")
        asset = Asset.objects.create(
            asset_tag="A1", serial_number="S1", category="LAPTOP", current_site=self.site
        )
        self.url = f"/api/v1/assets/{asset.pk}/"

    def test_asset_edit_records_old_and_new_values(self):
        self.client.patch(self.url, {"serial_number": "S2"})
        log = AuditLog.objects.get()
        self.assertEqual(log.action, "ASSET_UPDATE")
        self.assertEqual(log.actor_user, self.technician)
        self.assertEqual(
            log.metadata["changes"], {"serial_number": {"from": "S1", "to": "S2"}}
        )

    def test_custodian_edit_is_recorded(self):
        alex = Custodian.objects.create(
            staff_code="E1", full_name="Alex Smith", work_email="alex@example.com", site=self.site
        )
        self.client.patch(f"/api/v1/custodians/{alex.pk}/", {"employment_status": "LEAVER"})
        self.assertEqual(AuditLog.objects.get().action, "CUSTODIAN_UPDATE")

    def test_saving_without_changes_records_nothing(self):
        self.client.patch(self.url, {"serial_number": "S1"})
        self.assertFalse(AuditLog.objects.exists())