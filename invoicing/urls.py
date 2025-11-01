from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import CompanyViewSet, ClientViewSet, InvoiceViewSet, MyStoreViewSet

router = DefaultRouter()
router.register(r"companies", CompanyViewSet, basename="company")
router.register(r"clients", ClientViewSet, basename="client")
router.register(r"invoices", InvoiceViewSet, basename="invoice")
router.register(r"my-stores", MyStoreViewSet, basename="my-store")

urlpatterns = [
    path("", include(router.urls)),

]
