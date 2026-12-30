from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.utils.functional import cached_property
from django.views.generic import DetailView, FormView, ListView, TemplateView, CreateView
from django.http import Http404

from rest_framework.exceptions import ValidationError

from inventory.models import Asset, LifecycleEvent, Custodian
from inventory.services.lifecycle import transition_asset, NOTES_REQUIRED_EVENTS, can_record_event, register_asset

from .forms import AssetFilterForm, HandoverForm, AssetActionForm, DecommissionForm, ReasonForm, AssetCreateForm, RepairReturnForm


HANDOVER_EVENTS = {
    Asset.LifecycleStatus.IN_STOCK: LifecycleEvent.EventType.ALLOCATE,
    Asset.LifecycleStatus.DEPLOYED: LifecycleEvent.EventType.TRANSFER,
}

ASSET_ACTIONS = {
    "check-in": LifecycleEvent.EventType.CHECK_IN,
    "send-to-repair": LifecycleEvent.EventType.REPAIR_OUT,
    "return-from-repair": LifecycleEvent.EventType.REPAIR_RETURN,
    "decommission": LifecycleEvent.EventType.DECOMMISSION,
    "report-lost": LifecycleEvent.EventType.REPORT_LOST,
    "mark-found": LifecycleEvent.EventType.MARK_FOUND,
    "reinstate": LifecycleEvent.EventType.REINSTATE,
}


class HomeView(LoginRequiredMixin, TemplateView):
    template_name = "web/home.html"


class AssetListView(LoginRequiredMixin, ListView):
    template_name = "web/asset_list.html"
    context_object_name = "assets"
    paginate_by = 25

    def get_queryset(self):
        assets = Asset.objects.select_related(
            "current_site", "current_custodian"
        ).order_by("asset_tag")

        self.filter_form = AssetFilterForm(self.request.GET)
        self.filter_form.is_valid()
        filters = self.filter_form.cleaned_data

        if search := filters.get("q"):
            assets = assets.filter(
                Q(asset_tag__icontains=search)
                | Q(serial_number__icontains=search)
                | Q(hostname__icontains=search)
                | Q(manufacturer__icontains=search)
                | Q(model__icontains=search)
                | Q(current_custodian__full_name__icontains=search)
            )
        if status := filters.get("status"):
            assets = assets.filter(lifecycle_status=status)
        if category := filters.get("category"):
            assets = assets.filter(category=category)
        if site := filters.get("site"):
            assets = assets.filter(current_site=site)
        return assets

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["filter_form"] = self.filter_form
        return context

class AssetCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    template_name = "web/asset_create.html"
    form_class = AssetCreateForm

    def test_func(self):
        return self.request.user.can_manage_assets

    def form_valid(self, form):
        asset = register_asset(
            actor_user=self.request.user,
            ip_address=self.request.META.get("REMOTE_ADDR"),
            **form.cleaned_data,
        )
        return redirect("web:asset-detail", pk=asset.pk)

class AssetDetailView(LoginRequiredMixin, DetailView):
    template_name = "web/asset_detail.html"
    context_object_name = "asset"
    queryset = Asset.objects.select_related("current_site", "current_custodian")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["events"] = self.object.lifecycle_events.select_related(
            "from_custodian", "to_custodian", "to_site", "performed_by"
        ).order_by("-created_at", "-pk")
        context["can_hand_over"] = (
            self.request.user.can_manage_assets
            and self.object.lifecycle_status in HANDOVER_EVENTS
        )

        if self.request.user.can_manage_assets:
            context["actions"] = [
                (action, event_type.label)
                for action, event_type in ASSET_ACTIONS.items()
                if can_record_event(self.object, event_type, self.request.user)
            ]

        return context

class AssetTransitionView(LoginRequiredMixin, UserPassesTestMixin, FormView):
    """Shared behaviour for every page that records a lifecycle event."""

    def test_func(self):
        return self.request.user.can_manage_assets

    def get_event_type(self):
        raise NotImplementedError

    @cached_property
    def asset(self):
        return get_object_or_404(Asset, pk=self.kwargs["pk"])

    @cached_property
    def event_type(self):
        event_type = self.get_event_type()
        if not can_record_event(self.asset, event_type, self.request.user):
            raise Http404
        return event_type

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["asset"] = self.asset
        context["event_type"] = self.event_type
        return context

    def record_event(self, event_type, **data):
        transition_asset(
            asset_id=self.asset.pk,
            event_type=event_type,
            actor_user=self.request.user,
            ip_address=self.request.META.get("REMOTE_ADDR"),
            **data,
        )

    def form_valid(self, form):
        try:
            self.record_event(self.event_type, **form.cleaned_data)
        except ValidationError as error:
            for field, message in error.detail.items():
                form.add_error(field if field in form.fields else None, message)
            return self.form_invalid(form)
        return redirect("web:asset-detail", pk=self.asset.pk)


class AssetHandoverView(AssetTransitionView):
    template_name = "web/asset_handover.html"
    form_class = HandoverForm

    def get_event_type(self):
        return HANDOVER_EVENTS.get(self.asset.lifecycle_status)


class RepairReturnView(AssetTransitionView):
    template_name = "web/asset_action.html"
    form_class = RepairReturnForm

    def get_event_type(self):
        return LifecycleEvent.EventType.REPAIR_RETURN

    @cached_property
    def previous_custodian(self):
        sent_out = self.asset.lifecycle_events.filter(
            event_type=LifecycleEvent.EventType.REPAIR_OUT
        ).first()
        custodian = sent_out.from_custodian if sent_out else None
        if custodian and custodian.employment_status == Custodian.EmploymentStatus.ACTIVE:
            return custodian
        return None

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "previous_custodian": self.previous_custodian}

    @transaction.atomic
    def record_event(self, event_type, return_to="stock", **data):
        super().record_event(event_type, **data)
        if return_to == "custodian":
            super().record_event(
                LifecycleEvent.EventType.ALLOCATE,
                to_custodian=self.previous_custodian,
                notes="Given back after repair",
            )


class AssetActionView(AssetTransitionView):
    template_name = "web/asset_action.html"

    def get_event_type(self):
        return ASSET_ACTIONS.get(self.kwargs["action"])

    def get_form_class(self):
        if self.event_type == LifecycleEvent.EventType.DECOMMISSION:
            return DecommissionForm

        if self.event_type in NOTES_REQUIRED_EVENTS:
            return ReasonForm
        
        return AssetActionForm
