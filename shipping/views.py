import requests
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny

from .models import ShippingMethod, ShippingRate, ParcelLocker
from .serializers import ShippingMethodSerializer, ParcelLockerSerializer


class ShippingMethodViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ShippingMethod.objects.filter(is_active=True)
    serializer_class = ShippingMethodSerializer
    permission_classes = [AllowAny]

    @action(detail=True, methods=['post'])
    def calculate_rate(self, request, pk=None):
        method = self.get_object()
        weight = float(request.data.get('weight', 0))
        try:
            rate = ShippingRate.objects.get(
                shipping_method=method,
                weight_from__lte=weight,
                weight_to__gte=weight
            )
            return Response({'price': float(rate.price), 'eta': method.estimated_delivery_time})
        except ShippingRate.DoesNotExist:
            return Response({'error': 'Rate not found'}, status=400)


class ParcelLockerViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ParcelLocker.objects.filter(is_active=True)
    serializer_class = ParcelLockerSerializer
    permission_classes = [AllowAny]

    @action(detail=False, methods=['get'])
    def near(self, request):
        lat = request.query_params.get('lat')
        lng = request.query_params.get('lng')
        if not lat or not lng:
            return Response({'error': 'lat and lng required'}, status=400)
        resp = requests.get(
            'https://api-shipx-pl.easypack24.net/v1/points',
            params={'relative_point': f'{lat},{lng}', 'limit': 10}
        )
        return Response(resp.json())
