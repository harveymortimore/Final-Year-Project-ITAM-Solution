from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.utils.functional import cached_property
from django.views.generic import DetailView, FormView, ListView, TemplateView
from rest_framework.exceptions import ValidationError

from inventory.models import Asset, LifecycleEvent
from inventory.services.lifecycle import transition_asset

from .forms import AssetFilterForm, HandoverForm


HANDOVER_EVENTS = {
    Asset.LifecycleStatus.IN_STOCK: LifecycleEvent.EventType.ALLOCATE,
    Asset.LifecycleStatus.DEPLOYED: LifecycleEvent.EventType.TRANSFER,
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

class AssetDetailView(LoginRequiredMixin, DetailView):
    template_name = "web/asset_detail.html"
    context_object_name = "asset"
    queryset = Asset.objects.select_related("current_site", "current_custodian")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["events"] = self.object.lifecycle_events.select_related(
            "from_custodian", "to_custodian", "to_site", "performed_by"
        )
        context["can_hand_over"] = (
            self.request.user.can_manage_assets
            and self.object.lifecycle_status in HANDOVER_EVENTS
        )
        return context

class AssetHandoverView(LoginRequiredMixin, UserPassesTestMixin, FormView):
    template_name = "web/asset_handover.html"
    form_class = HandoverForm

    def test_func(self):
        return self.request.user.can_manage_assets

    @cached_property
    def asset(self):
        return get_object_or_404(
            Asset, pk=self.kwargs["pk"], lifecycle_status__in=HANDOVER_EVENTS
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["asset"] = self.asset
        return context

    def form_valid(self, form):
        try:
            transition_asset(
                asset_id=self.asset.pk,
                event_type=HANDOVER_EVENTS[self.asset.lifecycle_status],
                actor_user=self.request.user,
                to_custodian=form.cleaned_data["to_custodian"],
                to_site=form.cleaned_data["to_site"],
                notes=form.cleaned_data["notes"],
                ip_address=self.request.META.get("REMOTE_ADDR"),
            )
        except ValidationError as error:
            for field, message in error.detail.items():
                form.add_error(field if field in form.fields else None, message)
            return self.form_invalid(form)
        return redirect("web:asset-detail", pk=self.asset.pk)