from datetime import date, timedelta
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from inventory.models import Asset, Custodian, LifecycleEvent, Site

User = get_user_model()


class Command(BaseCommand):
    help = "Seeds realistic SME sites, staff custodians, role users, and hardware assets."

    @transaction.atomic
    def handle(self, *args, **options):
        # users for RBAC testing (Admin, Technician, Auditor)
        admin_user, _ = User.objects.update_or_create(
            username="admin_demo",
            defaults={"email": "admin@sme-demo.co.uk", "role": User.Role.ADMIN},
        )
        admin_user.set_password("DemoPass123!")
        admin_user.save()

        tech_user, _ = User.objects.update_or_create(
            username="tech_demo",
            defaults={"email": "tech@sme-demo.co.uk", "role": User.Role.TECHNICIAN},
        )
        tech_user.set_password("DemoPass123!")
        tech_user.save()

        standard_user, _ = User.objects.update_or_create(
            username="user_demo",
            defaults={"email": "user@sme-demo.co.uk", "role": User.Role.USER},
        )
        standard_user.set_password("DemoPass123!")
        standard_user.save()

        # Test Sites (HQ, Retail Store, Distribution Hub)
        hq, _ = Site.objects.update_or_create(
            site_code="PORTS-HQ",
            defaults={"name": "Portsmouth Head Office", "city": "Portsmouth"},
        )
        store, _ = Site.objects.update_or_create(
            site_code="SOUTH-01",
            defaults={"name": "Southsea Retail Branch", "city": "Portsmouth"},
        )
        hub, _ = Site.objects.update_or_create(
            site_code="SOTON-WH",
            defaults={"name": "Southampton Stock Hub", "city": "Southampton"},
        )

        # 3. Custodians (including 1 LEAVER to test ISO 27001 Control 5.11 alerts later)
        sarah, _ = Custodian.objects.update_or_create(
            staff_code="EMP-101",
            defaults={
                "full_name": "Sarah Jenkins",
                "work_email": "s.jenkins@sme-demo.co.uk",
                "department": "Finance",
                "site": hq,
                "employment_status": Custodian.EmploymentStatus.ACTIVE,
            },
        )
        marcus, _ = Custodian.objects.update_or_create(
            staff_code="EMP-102",
            defaults={
                "full_name": "Marcus Patel",
                "work_email": "m.patel@sme-demo.co.uk",
                "department": "Retail Operations",
                "site": store,
                "employment_status": Custodian.EmploymentStatus.ACTIVE,
            },
        )
        leaver, _ = Custodian.objects.update_or_create(
            staff_code="EMP-103",
            defaults={
                "full_name": "Tom Bradley",
                "work_email": "t.bradley@sme-demo.co.uk",
                "department": "Logistics",
                "site": hub,
                "employment_status": Custodian.EmploymentStatus.LEAVER,
            },
        )

        # Test Hardware Assets across lifecycle states
        today = date.today()
        sample_assets = [
            {
                "asset_tag": "HAM-LAP-001",
                "serial_number": "PF4A1001",
                "hostname": "PORTS-FIN-01",
                "category": Asset.Category.LAPTOP,
                "manufacturer": "Lenovo",
                "model": "ThinkPad L14 Gen 4",
                "lifecycle_status": Asset.LifecycleStatus.DEPLOYED,
                "current_site": hq,
                "current_custodian": sarah,
                "os_name": "Windows 11 Pro",
                "os_build": "22631.4317",
                "last_patch_date": today - timedelta(days=4),
            },
            {
                "asset_tag": "HAM-LAP-002",
                "serial_number": "PF4A1002",
                "hostname": "SOTON-LOG-02",
                "category": Asset.Category.LAPTOP,
                "manufacturer": "Lenovo",
                "model": "ThinkPad L14 Gen 3",
                "lifecycle_status": Asset.LifecycleStatus.DEPLOYED,
                "current_site": hub,
                "current_custodian": leaver,  # Unreturned leaver laptop
                "os_name": "Windows 11 Pro",
                "os_build": "22621.3007",
                "last_patch_date": today - timedelta(days=28),
            },
            {
                "asset_tag": "HAM-HHT-001",
                "serial_number": "ZB992011",
                "category": Asset.Category.HHT,
                "manufacturer": "Zebra",
                "model": "TC21 Touch Computer",
                "lifecycle_status": Asset.LifecycleStatus.DEPLOYED,
                "current_site": store,
                "current_custodian": marcus,
            },
            {
                "asset_tag": "HAM-WKS-001",
                "serial_number": "DL883104",
                "hostname": "PORTS-SPARE-01",
                "category": Asset.Category.WORKSTATION,
                "manufacturer": "Dell",
                "model": "OptiPlex 7010",
                "lifecycle_status": Asset.LifecycleStatus.IN_STOCK,
                "current_site": hq,
                "current_custodian": None,
            },
            {
                "asset_tag": "HAM-PAY-001",
                "serial_number": "VX551902",
                "category": Asset.Category.PAYMENT_TERMINAL,
                "manufacturer": "Verifone",
                "model": "P400 Plus",
                "lifecycle_status": Asset.LifecycleStatus.IN_REPAIR,
                "current_site": store,
                "current_custodian": None,
                "notes": "Keypad fault - RMA #4419",
            },
            {
                "asset_tag": "HAM-SRV-001",
                "serial_number": "HP110294",
                "hostname": "PORTS-OLD-DC",
                "category": Asset.Category.SERVER,
                "manufacturer": "HPE",
                "model": "ProLiant MicroServer Gen10",
                "lifecycle_status": Asset.LifecycleStatus.DECOMMISSIONED,
                "current_site": hq,
                "current_custodian": None,
                "disposal_reference": "CERT-WIPE-2026-089",
            },
        ]

        for item in sample_assets:
            asset, created = Asset.objects.update_or_create(
                asset_tag=item["asset_tag"], defaults=item
            )
            if created:
                LifecycleEvent.objects.create(
                    asset=asset,
                    event_type=LifecycleEvent.EventType.REGISTER,
                    from_status="",
                    to_status=asset.lifecycle_status,
                    to_custodian=asset.current_custodian,
                    to_site=asset.current_site,
                    performed_by=admin_user,
                    notes="Initial demo seed record",
                )

        self.stdout.write(self.style.SUCCESS("Demo dataset seeded successfully."))