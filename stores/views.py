from django.shortcuts import get_object_or_404
from django.db import transaction
from django.core.exceptions import ValidationError
from django.utils.text import slugify
from rest_framework import viewsets, status, filters, parsers
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.generics import RetrieveAPIView, ListAPIView
from rest_framework.views import APIView

from .models import Store
from .serializers import (
    StoreSerializer,
    StoreBySlugSerializer,
    AllStoreSerializer,
    StoreCreateSerializer
)
from orders.services import TpayClient
import requests
import logging
import json
from urllib.parse import unquote

logger = logging.getLogger(__name__)


# -------------------------
# VIEWSET główny dla Store
# -------------------------
class StoreViewSet(viewsets.ModelViewSet):
    """
    CRUD dla sklepów.
    - list: lista wszystkich sklepów (superuser) albo tylko swoich
    - create: tworzy sklep i rejestruje w Tpay
    - retrieve: pobiera sklep po ID
    - update/partial_update: edytuje dane sklepu
    - destroy: usuwa sklep (tylko owner/superuser)
    """
    queryset = Store.objects.all()
    serializer_class = StoreSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [parsers.MultiPartParser, parsers.FormParser, parsers.JSONParser]

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return Store.objects.all()
        return Store.objects.filter(owner=user)

    def perform_create(self, serializer):
        with transaction.atomic():
            store = serializer.save(owner=self.request.user, slug=slugify(serializer.validated_data["name"]))

            # rejestracja w Tpay
            client = TpayClient()
            try:
                resp = client.create_account(client.build_account_payload(store))
                account_id = (
                    resp.get("id")
                    or resp.get("accountId")
                    or resp.get("data", {}).get("id")
                )
                if not account_id:
                    raise ValueError("Brak ID konta w odpowiedzi Tpay")

                store.tpay_account_id = str(account_id)
                store.save(update_fields=["tpay_account_id"])

            except Exception as exc:
                logger.exception("Błąd rejestracji w Tpay: %s", exc)
                transaction.set_rollback(True)
                raise ValidationError(f"Błąd rejestracji w Tpay: {exc}")

    @action(detail=True, methods=["get"], permission_classes=[AllowAny])
    def by_slug(self, request, pk=None):
        """
        /stores/{id}/by_slug/
        Zwraca sklep po slugu.
        """
        store = self.get_object()
        serializer = StoreBySlugSerializer(store)
        return Response(serializer.data)


# -------------------------
# POJEDYNCZE WIDOKI
# -------------------------

class StoreDetailAPIView(RetrieveAPIView):
    queryset = Store.objects.all()
    serializer_class = StoreSerializer
    permission_classes = [AllowAny]


class StoreDetailBySlugAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, slug):
        decoded_slug = unquote(slug)
        store = get_object_or_404(Store, slug=decoded_slug)
        serializer = StoreBySlugSerializer(store)
        return Response(serializer.data)


class StoreListAPIView(ListAPIView):
    permission_classes = [AllowAny]
    queryset = Store.objects.all()
    serializer_class = AllStoreSerializer
    filter_backends = [filters.SearchFilter]
    search_fields = ["name", "location"]


class StoreListForOwnerAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        if request.user.is_superuser:
            stores = Store.objects.all()
        else:
            stores = Store.objects.filter(owner=user)

        serializer = StoreSerializer(stores, many=True)
        return Response(serializer.data, status=200)


class EditStoreAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, slug):
        store = get_object_or_404(Store, slug=slug, owner=request.user)
        serializer = StoreSerializer(store, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=400)
