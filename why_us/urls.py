from django.urls import path
from .views import ReasonListView, StoreWhyUsListView

urlpatterns = [
    path('', ReasonListView.as_view(), name='why-us'),
    path('stores/<str:store_slug>/why-us/', StoreWhyUsListView.as_view(), name='store-why-us-list'),
]
