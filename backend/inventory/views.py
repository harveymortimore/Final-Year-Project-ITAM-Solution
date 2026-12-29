from datetime import date, timedelta
from django.contrib.admin import site
from django.db import transaction
from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from audit.models import AuditLog
from audit.mixins import AuditUpdateMixin
from .serializers import (
    AssetDetailSerializer,
    AssetSerializer,
    AssetTransitionSerializer,
    CustodianSerializer,
    SiteSerializer,
)
from .services.lifecycle import transition_asset
from accounts.permissions import IsAdminOrReadOnly, IsAdminOrTechnicianOrReadOnly
from .models import Asset, Custodian, LifecycleEvent, Site

def get_site(params):
    site_id = params.get("site")
    if not site_id:
        return None
    try:
        return Site.objects.get(pk=site_id)
    except (ValueError, Site.DoesNotExist):
        raise ValidationError({"site": "Enter a valid site ID."})
    
class SiteViewSet(AuditUpdateMixin, viewsets.ModelViewSet):
    audit_entity = "SITE"

    queryset = Site.objects.all()
    serializer_class = SiteSerializer
    permission_classes = [IsAdminOrReadOnly]

@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter("employment_status", str, enum=["ACTIVE", "LEAVER"]),
            OpenApiParameter("site", int, description="Filter by Site ID"),
        ]
    )
)
class CustodianViewSet(AuditUpdateMixin, viewsets.ModelViewSet):
    audit_entity = "CUSTODIAN"

    queryset = Custodian.objects.select_related("site").all()
    serializer_class = CustodianSerializer
    permission_classes = [IsAdminOrTechnicianOrReadOnly]
    filter_backends = [filters.SearchFilter]
    search_fields = ["staff_code", "full_name", "work_email", "department"]

    def get_queryset(self):
        qs = super().get_queryset()
        status = self.request.query_params.get("employment_status")
        site = get_site(self.request.query_params)
        if status:
            qs = qs.filter(employment_status=status)
        if site:
            qs = qs.filter(site=site)
        return qs

@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter("status", str, enum=Asset.LifecycleStatus.values),
            OpenApiParameter("category", str, enum=Asset.Category.values),
            OpenApiParameter("site", int, description="Filter by Site ID"),
            OpenApiParameter("stale_patch", bool, description="Only endpoints unpatched >14 days"),
        ]
    )
)
class AssetViewSet(AuditUpdateMixin, viewsets.ModelViewSet):
    audit_entity = "ASSET"
    
    queryset = Asset.objects.select_related("current_site", "current_custodian").all()
    permission_classes = [IsAdminOrTechnicianOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["asset_tag", "serial_number", "hostname", "manufacturer", "model"]
    ordering_fields = ["asset_tag", "updated_at", "last_patch_date", "lifecycle_status"]
    http_method_names = ["get", "post", "patch", "head", "options"]  # Disallow DELETE requests

    def get_serializer_class(self):
        if self.action == "retrieve":
            return AssetDetailSerializer
        if self.action == "transition":
            return AssetTransitionSerializer
        return AssetSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params

        if status := params.get("status"):
            qs = qs.filter(lifecycle_status=status)
        if category := params.get("category"):
            qs = qs.filter(category=category)
        if site := get_site(params):
            qs = qs.filter(current_site=site)
        if params.get("stale_patch") == "true":
            cutoff = date.today() - timedelta(days=14)
            qs = qs.filter(
                Q(last_patch_date__lt=cutoff) | Q(last_patch_date__isnull=True),
                category__in=[Asset.Category.LAPTOP, Asset.Category.WORKSTATION, Asset.Category.SERVER],
            )
        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        asset = serializer.save(lifecycle_status=Asset.LifecycleStatus.IN_STOCK)
        LifecycleEvent.objects.create(
            asset=asset,
            event_type=LifecycleEvent.EventType.REGISTER,
            from_status="",
            to_status=Asset.LifecycleStatus.IN_STOCK,
            to_site=asset.current_site,
            performed_by=self.request.user,
            notes="Registered via web portal",
        )
        AuditLog.objects.create(
            actor_user=self.request.user,
            action="ASSET_REGISTER",
            entity_type="ASSET",
            entity_id=str(asset.pk),
            metadata={"asset_tag": asset.asset_tag, "serial_number": asset.serial_number},
            ip_address=self.request.META.get("REMOTE_ADDR"),
        )

    @extend_schema(request=AssetTransitionSerializer, responses={200: AssetDetailSerializer})
    @action(detail=True, methods=["post"], url_path="transition")
    def transition(self, request, pk=None):
        asset_obj = self.get_object()
        serializer = AssetTransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        updated_asset = transition_asset(
            asset_id=asset_obj.pk,
            event_type=data["event_type"],
            actor_user=request.user,
            to_custodian=data.get("to_custodian"),
            to_site=data.get("to_site"),
            disposal_reference=data.get("disposal_reference", ""),
            notes=data.get("notes", ""),
            ip_address=request.META.get("REMOTE_ADDR"),
        )
        return Response(
            AssetDetailSerializer(updated_asset).data,
            status=status.HTTP_200_OK,
        )