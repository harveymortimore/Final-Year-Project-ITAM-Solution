from rest_framework.routers import DefaultRouter
from .views import AssetViewSet, CustodianViewSet, SiteViewSet

router = DefaultRouter()
router.register("sites", SiteViewSet, basename="site")
router.register("custodians", CustodianViewSet, basename="custodian")
router.register("assets", AssetViewSet, basename="asset")

urlpatterns = router.urls