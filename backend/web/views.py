from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q
from django.views.generic import ListView, TemplateView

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

        self.search = self.request.GET.get("q", "").strip()
        if self.search:
            assets = assets.filter(
                Q(asset_tag__icontains=self.search)
                | Q(serial_number__icontains=self.search)
                | Q(hostname__icontains=self.search)
                | Q(manufacturer__icontains=self.search)
                | Q(model__icontains=self.search)
                | Q(current_custodian__full_name__icontains=self.search)
            )
        return assets

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["search"] = self.search
        return context