from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .models import Asset, Site


class SiteFilterTests(APITestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(
            username="tester", email="tester@example.com", password="test-pass-123"
        )
        self.client.force_authenticate(user)
        self.hq = Site.objects.create(site_code="HQ", name="Head Office", city="Portsmouth")
        store = Site.objects.create(site_code="STORE", name="Store", city="Portsmouth")
        Asset.objects.create(
            asset_tag="A1", serial_number="S1", category="LAPTOP", current_site=self.hq
        )
        Asset.objects.create(
            asset_tag="A2", serial_number="S2", category="LAPTOP", current_site=store
        )

    def test_valid_site_filters_assets(self):
        response = self.client.get("/api/v1/assets/", {"site": self.hq.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

    def test_invalid_site_returns_400(self):
        for url in ("/api/v1/assets/", "/api/v1/custodians/"):
            with self.subTest(url=url):
                response = self.client.get(url, {"site": "abc"})
                self.assertEqual(response.status_code, 400)
                self.assertIn("site", response.data)

class ReinstateApiTests(APITestCase):
    def test_technician_cannot_reinstate_through_the_api(self):
        User = get_user_model()
        technician = User.objects.create_user(
            username="tech", email="tech@example.com", password="test-pass-123",
            role=User.Role.TECHNICIAN,
        )
        site = Site.objects.create(site_code="HQ", name="Head Office", city="Portsmouth")
        asset = Asset.objects.create(
            asset_tag="A1", serial_number="S1", category="LAPTOP", current_site=site,
            lifecycle_status=Asset.LifecycleStatus.DECOMMISSIONED,
            disposal_reference="CERT-1",
        )
        self.client.force_authenticate(technician)
        response = self.client.post(
            f"/api/v1/assets/{asset.pk}/transition/",
            {"event_type": "REINSTATE", "notes": "Wrong laptop"},
        )
        self.assertEqual(response.status_code, 403)
        asset.refresh_from_db()
        self.assertEqual(asset.lifecycle_status, Asset.LifecycleStatus.DECOMMISSIONED)

class AssetRegisterApiTests(APITestCase):
    def test_new_asset_starts_in_stock_with_history(self):
        User = get_user_model()
        technician = User.objects.create_user(
            username="tech", email="tech@example.com", password="test-pass-123",
            role=User.Role.TECHNICIAN,
        )
        site = Site.objects.create(site_code="HQ", name="Head Office", city="Portsmouth")
        self.client.force_authenticate(technician)
        response = self.client.post(
            "/api/v1/assets/",
            {
                "asset_tag": "A1",
                "serial_number": "S1",
                "category": "LAPTOP",
                "current_site": site.pk,
            },
        )
        self.assertEqual(response.status_code, 201)
        asset = Asset.objects.get()
        self.assertEqual(asset.lifecycle_status, Asset.LifecycleStatus.IN_STOCK)
        self.assertEqual(asset.lifecycle_events.get().performed_by, technician)