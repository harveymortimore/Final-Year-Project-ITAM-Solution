from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q
from django.views.generic import ListView, TemplateView, DetailView
from .forms import AssetFilterForm

from inventory.models import Asset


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
        return context