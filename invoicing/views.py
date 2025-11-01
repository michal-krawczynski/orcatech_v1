import os

from django.core import serializers
from django.db.models import Q
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.views import View
from rest_framework import viewsets, permissions, status, exceptions
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from weasyprint import HTML

from backend import settings
from stores.models import Store, validate_pl_nip, AddressType
from .nip_lookup import lookup_nip, NipLookupError
from .tasks import create_invoice_number, send_invoice_to_ksef

from .models import Company, Client, Invoice, KsefSubmission
from .serializers import (
    CompanySerializer,
    ClientSerializer,
    InvoiceSerializer,
    KsefSubmissionSerializer, StoreWithCompanySerializer, ClientSlimSerializer,
)

class IsCompanyOwner(permissions.BasePermission):
    """
    Pozwala działać tylko właścicielowi obiektu Company.
    Zakładamy, że user → company.owner.
    """
    def has_object_permission(self, request, view, obj):
        if isinstance(obj, Company):
            return obj.owner == request.user
        return obj.company.owner == request.user


class CompanyViewSet(viewsets.ModelViewSet):
    serializer_class   = CompanySerializer
    permission_classes = [permissions.IsAuthenticated]

    # ——— LISTA / SZCZEGÓŁY ———
    def get_queryset(self):
        user = self.request.user
        return Company.objects.filter(
            Q(store__owner=user)        # firma przypięta do sklepu usera
        )

    # ——— TWORZENIE ———
    def perform_create(self, serializer):
        """
        Przyjmij UUID sklepu (store) w payloadzie **lub** podepnij
        do domyślnego sklepu użytkownika.  W obu przypadkach sprawdź
        właściciela → nikomu nie pozwolimy utworzyć firmy w cudzym sklepie.
        """
        user      = self.request.user
        store_id  = self.request.data.get("store")

        if store_id:
            store = user.stores.filter(id=store_id).first()
            if not store:
                raise serializers.ValidationError(
                    {"store": "Ten sklep nie należy do Ciebie."}
                )
        else:
            # jeden sklep ⇢ bierz pierwszy; brak sklepu ⇢ błąd
            store = user.stores.first()
            if not store:
                raise serializers.ValidationError(
                    {"store": "Najpierw utwórz sklep."}
                )

        serializer.save(owner=user, store=store)


class ClientViewSet(viewsets.ModelViewSet):
    """CRUD klientów; 'list' zwraca wersję slim."""
    permission_classes = [permissions.IsAuthenticated]

    # --------- queryset ograniczony do sklepu ownera ---------
    def get_queryset(self):
        return Client.objects.filter(
            company__store__owner=self.request.user
        )

    # --------- dynamiczny wybór serializera ---------
    def get_serializer_class(self):
        if self.action == "list":
            return ClientSlimSerializer      # lekka lista do selecta
        return ClientSerializer              # retrieve / create / update / delete

    # --------- tworzenie: weryfikacja firm ---------
    def perform_create(self, serializer):
        company = serializer.validated_data.get("company")

        if company is None:
            # domyślna firma: pierwsza przypięta do sklepu usera
            company = Company.objects.filter(store__owner=self.request.user).first()
            if company is None:
                raise ValidationError({"company": "Najpierw utwórz firmę."})

        serializer.save(company=company)

    @action(detail=False, url_path="search")
    def search(self, request):
        q = request.query_params.get("nip", "").strip()

        if len(q) < 3:
            return Response([])

        qs = (
            Client.objects
            .filter(company__store__owner=request.user)
            .filter(
                Q(vat_id__icontains=q) |
                Q(name__icontains=q)
            )
            .order_by("name")[:10]
        )

        data = ClientSlimSerializer(qs, many=True).data
        return Response(data)

    @action(detail=False, methods=["get"], url_path=r"lookup/(?P<nip>\d{10})")
    def lookup(self, request, nip: str):
        # 1️⃣  lokalna walidacja
        try:
            validate_pl_nip(nip)
        except ValidationError:
            return Response({"detail": "Błędny NIP"}, status=400)

        # 2️⃣  call zewnętrznego API
        try:
            payload = lookup_nip(nip)
        except NipLookupError as e:
            return Response({"detail": str(e)}, status=502)

        return Response(payload)



class InvoiceViewSet(viewsets.ModelViewSet):
    """
    • lista / szczegóły    – tylko faktury firm przypiętych do sklepu zalogowanego użytkownika
    • create              – dodatkowa walidacja + generacja PDF
    • akcje send_to_ksef, ksef_status – bez zmian
    """
    serializer_class   = InvoiceSerializer
    permission_classes = [permissions.IsAuthenticated, IsCompanyOwner]

    # -------- queryset --------
    def get_queryset(self):
        return (
            Invoice.objects
            .filter(company__store__owner=self.request.user)
            .select_related("company", "client")
        )

    # -------- create --------
    def perform_create(self, serializer):
        company: Company = serializer.validated_data["company"]

        # 1️⃣  Walidacja – czy faktura nie jest wystawiana w cudzym sklepie?
        if company.store.owner_id != self.request.user.id:
            raise PermissionDenied("Nie możesz wystawić faktury z cudzym sklepem.")

        # 2️⃣  Zapis faktury
        invoice: Invoice = serializer.save()

        # 3️⃣  Generacja PDF bez­pośrednio po zapisie
        self._generate_pdf(invoice)

    def _seller_dict(self, company: Company) -> dict[str, str]:
        store: Store | None = getattr(company, "store", None)

        # adres ↓ (jak miałeś)
        address = (
            store.addresses.filter(type=AddressType.BUSINESS).first()
            if store else None
        )

        # 🔥  NEW  → logo (pełna ścieżka pliku  **lub**  base-64)
        logo_path = store.logo.path if store and store.logo else None

        return {
            "name": company.name,
            "street": address.street if address else company.street,
            "zip": address.zip if address else company.zip,
            "city": address.city if address else company.city,
            "nip": company.tax_id,
            "iban": company.bank_account,
            "email": store.email if store else company.owner.email,
            "phone": getattr(store, "phone_number", ""),
            "logo_path": logo_path,  # ← dodajemy do dict-a
        }

    # -------- pomocnicza metoda PDF --------
    def _generate_pdf(self, invoice: Invoice) -> None:
        """
        Renderuje szablon HTML → PDF i zapisuje do pola pdf_file (FileField)
        """
        seller = self._seller_dict(invoice.company)
        buyer = {
            "name": invoice.client.name,
            "street": invoice.client.street,
            "zip": invoice.client.zip,
            "city": invoice.client.city,
            "nip": invoice.client.vat_id,
            "email": invoice.client.email,
            "phone": invoice.client.phone,
        }

        html_string = render_to_string(
            "invoicing/pdf_invoice.html",
            {
                "invoice": invoice,
                "seller": seller,
                "buyer": buyer,
                "items": list(invoice.items.all()),
                "total_brutto": invoice.total_net + invoice.total_vat,
                "date_issue": invoice.date_issue.strftime("%d.%m.%Y"),
                "date_sale": invoice.date_sale.strftime("%d.%m.%Y"),
            }
        )

        # Ścieżka w MEDIA_ROOT
        filename = f"invoice_{invoice.id}.pdf"
        rel_path = os.path.join("invoices", filename)
        abs_path = os.path.join(settings.MEDIA_ROOT, rel_path)

        # Upewnij się, że katalog istnieje
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)

        # Render → zapis
        HTML(string=html_string, base_url=settings.BASE_DIR).write_pdf(abs_path)

        # Zapisz ścieżkę w modelu, jeśli masz FileField:
        if hasattr(invoice, "pdf_file"):
            invoice.pdf_file.name = rel_path
            invoice.save(update_fields=["pdf_file"])

    # -------- ręczne wysłanie do KSeF --------
    @action(detail=True, methods=["post"])
    def send_to_ksef(self, request, pk=None):
        invoice = self.get_object()
        create_invoice_number.delay(str(invoice.id))
        send_invoice_to_ksef.delay(str(invoice.id))
        return Response(
            {"detail": "Wysłano do KSeF – sprawdź status za chwilę"},
            status=status.HTTP_202_ACCEPTED,
        )

    # -------- sprawdzenie statusu KSeF --------
    @action(detail=True, methods=["get"])
    def ksef_status(self, request, pk=None):
        submission = self.get_object().ksef_submission
        data = KsefSubmissionSerializer(submission).data
        return Response(data)


class MyStoreViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class   = StoreWithCompanySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Store.objects.filter(owner=self.request.user)

