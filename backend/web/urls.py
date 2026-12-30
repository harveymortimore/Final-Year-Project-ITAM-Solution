from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from .views import HomeView, AssetListView, AssetDetailView, AssetHandoverView, AssetActionView, AssetCreateView, RepairReturnView

app_name = "web"

urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("assets/", AssetListView.as_view(), name="asset-list"),
    path("assets/new/", AssetCreateView.as_view(), name="asset-create"),
    path("assets/<int:pk>/", AssetDetailView.as_view(), name="asset-detail"),
    path("assets/<int:pk>/handover/", AssetHandoverView.as_view(), name="asset-handover"),
    path("assets/<int:pk>/return-from-repair/", RepairReturnView.as_view(), name="repair-return"),
    path("assets/<int:pk>/<slug:action>/", AssetActionView.as_view(), name="asset-action"),

    path(
        "login/",
        LoginView.as_view(
            template_name="web/login.html",
            redirect_authenticated_user=True,
        ),
        name="login",
    ),
    path("logout/", LogoutView.as_view(), name="logout"),
]