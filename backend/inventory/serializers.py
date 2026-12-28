from rest_framework import serializers
from .models import Asset, Custodian, LifecycleEvent, Site

class SiteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Site
        fields = ("id", "site_code", "name", "city", "is_active", "created_at")
        read_only_fields = ("id", "created_at")

class CustodianSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.site_code", read_only=True)

    class Meta:
        model = Custodian
        fields = (
            "id",
            "staff_code",
            "full_name",
            "work_email",
            "department",
            "site",
            "site_code",
            "employment_status",
            "created_at",
        )
        read_only_fields = ("id", "created_at")

class LifecycleEventSerializer(serializers.ModelSerializer):
    performed_by_username = serializers.CharField(source="performed_by.username", read_only=True, default=None)
    from_custodian_name = serializers.CharField(source="from_custodian.full_name", read_only=True, default=None)
    to_custodian_name = serializers.CharField(source="to_custodian.full_name", read_only=True, default=None)
    from_site_code = serializers.CharField(source="from_site.site_code", read_only=True, default=None)
    to_site_code = serializers.CharField(source="to_site.site_code", read_only=True, default=None)

    class Meta:
        model = LifecycleEvent
        fields = (
            "id",
            "event_type",
            "from_status",
            "to_status",
            "from_custodian",
            "from_custodian_name",
            "to_custodian",
            "to_custodian_name",
            "from_site",
            "from_site_code",
            "to_site",
            "to_site_code",
            "performed_by",
            "performed_by_username",
            "notes",
            "created_at",
        )

class AssetSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="current_site.site_code", read_only=True)
    site_name = serializers.CharField(source="current_site.name", read_only=True)
    custodian_name = serializers.CharField(
        source="current_custodian.full_name", read_only=True, default=None
    )

    class Meta:
        model = Asset
        fields = (
            "id",
            "asset_tag",
            "serial_number",
            "bios_uuid",
            "hostname",
            "category",
            "manufacturer",
            "model",
            "lifecycle_status",
            "current_site",
            "site_code",
            "site_name",
            "current_custodian",
            "custodian_name",
            "os_name",
            "os_build",
            "last_patch_date",
            "last_agent_seen_at",
            "disposal_reference",
            "notes",
            "created_at",
            "updated_at",
        )

        read_only_fields = (
            "id",
            "lifecycle_status",
            "current_custodian",
            "last_agent_seen_at",
            "disposal_reference",
            "created_at",
            "updated_at",
        )

class AssetDetailSerializer(AssetSerializer):
    lifecycle_events = LifecycleEventSerializer(many=True, read_only=True)

    class Meta(AssetSerializer.Meta):
        fields = AssetSerializer.Meta.fields + ("lifecycle_events",)

class AssetTransitionSerializer(serializers.Serializer):
    TRANSITION_CHOICES = [
        LifecycleEvent.EventType.ALLOCATE,
        LifecycleEvent.EventType.TRANSFER,
        LifecycleEvent.EventType.CHECK_IN,
        LifecycleEvent.EventType.REPAIR_OUT,
        LifecycleEvent.EventType.REPAIR_RETURN,
        LifecycleEvent.EventType.DECOMMISSION,
        LifecycleEvent.EventType.REPORT_LOST,
        LifecycleEvent.EventType.MARK_FOUND,
        LifecycleEvent.EventType.REINSTATE,
    ]

    event_type = serializers.ChoiceField(choices=TRANSITION_CHOICES)
    to_custodian = serializers.PrimaryKeyRelatedField(
        queryset=Custodian.objects.all(), required=False, allow_null=True
    )
    to_site = serializers.PrimaryKeyRelatedField(
        queryset=Site.objects.all(), required=False, allow_null=True
    )
    disposal_reference = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")