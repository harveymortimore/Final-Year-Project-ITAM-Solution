from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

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