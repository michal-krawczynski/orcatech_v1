from rest_framework import generics, permissions
from rest_framework.exceptions import NotFound

from stores.models import Store
from .models import Reason
from .serializers import ReasonSerializer

class ReasonListView(generics.ListAPIView):
    queryset = Reason.objects.all()
    serializer_class = ReasonSerializer


class StoreWhyUsListView(generics.ListAPIView):
    """
    GET /api/stores/{store_slug}/why-us/
    Returns all Reason entries for that store.
    """
    serializer_class = ReasonSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        slug = self.kwargs.get('store_slug')
        try:
            store = Store.objects.get(slug=slug)
        except Store.DoesNotExist:
            raise NotFound(detail="Store not found")
        return Reason.objects.filter(store=store).order_by('id')