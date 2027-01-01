from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from audit.models import AuditLog

from inventory.models import Asset, Custodian, LifecycleEvent, Site
from inventory.services.lifecycle import transition_asset


class AssetDetailTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="tester", email="tester@example.com", password="test-pass-123"
        )
        site = Site.objects.create(site_code="HQ", name="Head Office", city="Portsmouth")
        custodian = Custodian.objects.create(
            staff_code="E1", full_name="Alex Smith", work_email="alex@example.com", site=site
        )
        self.asset = Asset.objects.create(
            asset_tag="A1", serial_number="S1", category="LAPTOP", current_site=site
        )
        transition_asset(
            asset_id=self.asset.pk,
            event_type=LifecycleEvent.EventType.ALLOCATE,
            actor_user=self.user,
            to_custodian=custodian,
        )
        self.url = reverse("web:asset-detail", args=[self.asset.pk])

    def test_login_is_required(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('web:login')}?next={self.url}")

    def test_page_shows_asset_and_history(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertContains(response, "Alex Smith")
        self.assertContains(response, "Allocate")
        self.assertEqual(len(response.context["events"]), 1)

    def test_unknown_asset_returns_404(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("web:asset-detail", args=[99999]))
        self.assertEqual(response.status_code, 404)

class AssetHandoverTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.technician = User.objects.create_user(
            username="tech", email="tech@example.com", password="test-pass-123",
            role=User.Role.TECHNICIAN,
        )
        self.standard_user = User.objects.create_user(
            username="user", email="user@example.com", password="test-pass-123"
        )
        site = Site.objects.create(site_code="HQ", name="Head Office", city="Portsmouth")
        self.alex = Custodian.objects.create(
            staff_code="E1", full_name="Alex Smith", work_email="alex@example.com", site=site
        )
        self.leaver = Custodian.objects.create(
            staff_code="E2", full_name="Lee Jones", work_email="lee@example.com", site=site,
            employment_status=Custodian.EmploymentStatus.LEAVER,
        )
        self.asset = Asset.objects.create(
            asset_tag="A1", serial_number="S1", category="LAPTOP", current_site=site
        )
        self.url = reverse("web:asset-handover", args=[self.asset.pk])

    def test_technician_can_allocate_from_stock(self):
        self.client.force_login(self.technician)
        self.client.post(self.url, {"to_custodian": self.alex.pk})
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.current_custodian, self.alex)
        self.assertEqual(self.asset.lifecycle_status, Asset.LifecycleStatus.DEPLOYED)
        self.assertEqual(self.asset.lifecycle_events.get().performed_by, self.technician)

    def test_standard_user_is_refused(self):
        self.client.force_login(self.standard_user)
        response = self.client.post(self.url, {"to_custodian": self.alex.pk})
        self.assertEqual(response.status_code, 403)
        self.asset.refresh_from_db()
        self.assertIsNone(self.asset.current_custodian)

    def test_leaver_cannot_receive_a_device(self):
        self.client.force_login(self.technician)
        response = self.client.post(self.url, {"to_custodian": self.leaver.pk})
        self.assertContains(response, "Select a valid choice")
        self.asset.refresh_from_db()
        self.assertIsNone(self.asset.current_custodian)

class AssetActionTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.technician = User.objects.create_user(
            username="tech", email="tech@example.com", password="test-pass-123",
            role=User.Role.TECHNICIAN,
        )
        self.standard_user = User.objects.create_user(
            username="user", email="user@example.com", password="test-pass-123"
        )
        self.site = Site.objects.create(site_code="HQ", name="Head Office", city="Portsmouth")
        self.alex = Custodian.objects.create(
            staff_code="E1", full_name="Alex Smith", work_email="alex@example.com", site=self.site
        )
        self.client.force_login(self.technician)

    def create_asset(self, status, custodian=None):
        return Asset.objects.create(
            asset_tag="A1", serial_number="S1", category="LAPTOP", current_site=self.site,
            lifecycle_status=status, current_custodian=custodian,
        )

    def post(self, asset, action, data=None):
        response = self.client.post(
            reverse("web:asset-action", args=[asset.pk, action]), data or {}
        )
        asset.refresh_from_db()
        return response

    def test_check_in_returns_device_to_stock(self):
        asset = self.create_asset(Asset.LifecycleStatus.DEPLOYED, self.alex)
        self.post(asset, "check-in")
        self.assertEqual(asset.lifecycle_status, Asset.LifecycleStatus.IN_STOCK)
        self.assertIsNone(asset.current_custodian)

    def test_device_can_go_to_repair_and_back(self):
        asset = self.create_asset(Asset.LifecycleStatus.DEPLOYED, self.alex)
        self.post(asset, "send-to-repair")
        self.assertEqual(asset.lifecycle_status, Asset.LifecycleStatus.IN_REPAIR)
        self.post(asset, "return-from-repair", {"return_to": "stock"})
        self.assertEqual(asset.lifecycle_status, Asset.LifecycleStatus.IN_STOCK)

    def test_decommission_needs_a_disposal_reference(self):
        asset = self.create_asset(Asset.LifecycleStatus.IN_STOCK)
        self.post(asset, "decommission", {"disposal_reference": " "})
        self.assertEqual(asset.lifecycle_status, Asset.LifecycleStatus.IN_STOCK)
        self.post(asset, "decommission", {"disposal_reference": "CERT-1"})
        self.assertEqual(asset.lifecycle_status, Asset.LifecycleStatus.DECOMMISSIONED)

    def test_deployed_device_cannot_be_decommissioned(self):
        asset = self.create_asset(Asset.LifecycleStatus.DEPLOYED, self.alex)
        response = self.post(asset, "decommission", {"disposal_reference": "CERT-1"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(asset.lifecycle_status, Asset.LifecycleStatus.DEPLOYED)

    def test_lost_device_needs_a_reason_and_can_be_found(self):
        asset = self.create_asset(Asset.LifecycleStatus.DEPLOYED, self.alex)
        self.post(asset, "report-lost")
        self.assertEqual(asset.lifecycle_status, Asset.LifecycleStatus.DEPLOYED)
        self.post(asset, "report-lost", {"notes": "Left on a train"})
        self.assertEqual(asset.lifecycle_status, Asset.LifecycleStatus.LOST)
        self.assertEqual(asset.lifecycle_events.get().from_custodian, self.alex)
        self.post(asset, "mark-found")
        self.assertEqual(asset.lifecycle_status, Asset.LifecycleStatus.IN_STOCK)

    def test_only_an_admin_can_reinstate(self):
        asset = self.create_asset(Asset.LifecycleStatus.IN_STOCK)
        self.post(asset, "decommission", {"disposal_reference": "CERT-1"})
        response = self.post(asset, "reinstate", {"notes": "Wrong laptop"})
        self.assertEqual(response.status_code, 404)

        self.technician.role = get_user_model().Role.ADMIN
        self.technician.save()
        self.post(asset, "reinstate", {"notes": "Wrong laptop"})
        self.assertEqual(asset.lifecycle_status, Asset.LifecycleStatus.IN_STOCK)
        self.assertEqual(asset.disposal_reference, "")

    def test_standard_user_is_refused(self):
        asset = self.create_asset(Asset.LifecycleStatus.DEPLOYED, self.alex)
        self.client.force_login(self.standard_user)
        response = self.post(asset, "check-in")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(asset.lifecycle_status, Asset.LifecycleStatus.DEPLOYED)

class AssetCreateTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.technician = User.objects.create_user(
            username="tech", email="tech@example.com", password="test-pass-123",
            role=User.Role.TECHNICIAN,
        )
        self.standard_user = User.objects.create_user(
            username="user", email="user@example.com", password="test-pass-123"
        )
        self.site = Site.objects.create(site_code="HQ", name="Head Office", city="Portsmouth")
        self.url = reverse("web:asset-create")
        self.data = {
            "asset_tag": "A1",
            "serial_number": "S1",
            "category": "LAPTOP",
            "current_site": self.site.pk,
        }
        self.client.force_login(self.technician)

    def test_new_asset_starts_in_stock_with_history(self):
        response = self.client.post(self.url, self.data)
        asset = Asset.objects.get()
        self.assertRedirects(response, reverse("web:asset-detail", args=[asset.pk]))
        self.assertEqual(asset.lifecycle_status, Asset.LifecycleStatus.IN_STOCK)
        event = asset.lifecycle_events.get()
        self.assertEqual(event.event_type, LifecycleEvent.EventType.REGISTER)
        self.assertEqual(event.performed_by, self.technician)
        self.assertEqual(AuditLog.objects.get().action, "ASSET_REGISTER")

    def test_duplicate_serial_number_is_refused(self):
        self.client.post(self.url, self.data)
        response = self.client.post(self.url, {**self.data, "asset_tag": "A2"})
        self.assertContains(response, "already exists")
        self.assertEqual(Asset.objects.count(), 1)

    def test_closed_site_cannot_be_chosen(self):
        self.site.is_active = False
        self.site.save()
        response = self.client.post(self.url, self.data)
        self.assertContains(response, "Select a valid choice")
        self.assertEqual(Asset.objects.count(), 0)

    def test_standard_user_is_refused(self):
        self.client.force_login(self.standard_user)
        response = self.client.post(self.url, self.data)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Asset.objects.count(), 0)

class RepairReturnTests(TestCase):
    def setUp(self):
        User = get_user_model()
        technician = User.objects.create_user(
            username="tech", email="tech@example.com", password="test-pass-123",
            role=User.Role.TECHNICIAN,
        )
        site = Site.objects.create(site_code="HQ", name="Head Office", city="Portsmouth")
        self.alex = Custodian.objects.create(
            staff_code="E1", full_name="Alex Smith", work_email="alex@example.com", site=site
        )
        self.asset = Asset.objects.create(
            asset_tag="A1", serial_number="S1", category="LAPTOP", current_site=site,
            lifecycle_status=Asset.LifecycleStatus.DEPLOYED, current_custodian=self.alex,
        )
        transition_asset(
            asset_id=self.asset.pk,
            event_type=LifecycleEvent.EventType.REPAIR_OUT,
            actor_user=technician,
        )
        self.url = reverse("web:repair-return", args=[self.asset.pk])
        self.client.force_login(technician)

    def test_device_can_go_back_to_the_same_person(self):
        self.client.post(self.url, {"return_to": "custodian"})
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.lifecycle_status, Asset.LifecycleStatus.DEPLOYED)
        self.assertEqual(self.asset.current_custodian, self.alex)
        events = self.asset.lifecycle_events.order_by("pk").values_list("event_type", flat=True)
        self.assertEqual(list(events), ["REPAIR_OUT", "REPAIR_RETURN", "ALLOCATE"])

    def test_device_can_go_to_stock(self):
        self.client.post(self.url, {"return_to": "stock"})
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.lifecycle_status, Asset.LifecycleStatus.IN_STOCK)
        self.assertIsNone(self.asset.current_custodian)

    def test_a_choice_is_required(self):
        response = self.client.post(self.url, {})
        self.assertContains(response, "This field is required")
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.lifecycle_status, Asset.LifecycleStatus.IN_REPAIR)

    def test_leaver_is_not_offered(self):
        self.alex.employment_status = Custodian.EmploymentStatus.LEAVER
        self.alex.save()
        response = self.client.get(self.url)
        self.assertNotContains(response, "Alex Smith")
        self.client.post(self.url, {})
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.lifecycle_status, Asset.LifecycleStatus.IN_STOCK)