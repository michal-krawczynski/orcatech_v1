# orders/webhooks.py
import base64, json, requests
import logging
from datetime import timezone

from cryptography.x509 import load_pem_x509_certificate
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse, HttpResponseBadRequest, HttpResponse
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from backend import settings
from orders.models import PaymentTransaction

logger = logging.getLogger(__name__)

SIGN_CERT_URL = "https://secure.sandbox.tpay.com/x509/notifications-jws.pem"
CA_CERT_URL   = "https://secure.sandbox.tpay.com/x509/tpay-jws-root.pem"

@csrf_exempt                     # Tpay nie wysyła CSRF‑tokena
def tpay_marketplace_notify(request):
    jws = request.headers.get("X-JWS-Signature")
    if not jws:
        return HttpResponseBadRequest("Missing JWS")

    hdr_b64, pl_b64, sig_b64 = jws.split(".")
    hdr = json.loads(base64.urlsafe_b64decode(hdr_b64 + "=="))
    cert_url = hdr["x5u"]
    if not cert_url.startswith("https://secure.sandbox.tpay.com"):
        return HttpResponseBadRequest("Bad x5u")

    cert_pem = requests.get(cert_url, timeout=5).content
    ca_pem   = requests.get(CA_CERT_URL, timeout=5).content
    cert = load_pem_x509_certificate(cert_pem, default_backend())
    ca   = load_pem_x509_certificate(ca_pem,  default_backend())
    if cert.issuer != ca.subject:
        return HttpResponseBadRequest("Cert not issued by Tpay CA")

    data_to_verify = f"{hdr_b64}.{pl_b64}".encode()
    try:
        cert.public_key().verify(
            base64.urlsafe_b64decode(sig_b64 + "=="),
            data_to_verify,
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
    except Exception:
        return HttpResponseBadRequest("Bad signature")

    payload = json.loads(request.body)
    if payload["data"]["transactionStatus"] != "correct":
        return HttpResponseBadRequest("Not paid")

    tx = PaymentTransaction.objects.get(
        tpay_transaction_id=payload["data"]["transactionId"]
    )
    tx.status = PaymentTransaction.Status.PAID
    tx.save(update_fields=["status"])
    tx.order.set_paid()

    return JsonResponse({"result": True})


@api_view(['POST'])
@permission_classes([AllowAny])
@csrf_exempt
def tpay_webhook(request):
    data = request.data
    trx_id  = data.get('transactionId')
    status  = data.get('status')      # PENDING / PAID / CANCELED
    op_nr   = data.get('operationNr') # pojedyncza operacja – zapisujemy każdej child-pay

    txs = PaymentTransaction.objects.filter(transaction_id=trx_id)
    if not txs.exists():
        return HttpResponse(status=404)

    new_status = 'PAID' if status == 'PAID' else 'FAILED'
    now = timezone.now()

    for tx in txs:                    # wszystkie podległe sklepy
        tx.status = new_status
        tx.operation_nr = op_nr
        tx.updated_at = now
        tx.save(update_fields=['status', 'operation_nr', 'updated_at'])

        # zmiana statusu child-order
        order = tx.order
        if new_status == 'PAID':
            order.set_paid()

    return HttpResponse(status=200)


class FurgonetkaWebhookView(APIView):
    """
    Endpoint do odbioru webhooków z Furgonetki.
    Sprawdza nagłówek X-Furgon­etka-Token i zapisuje payload.
    """
    authentication_classes = []  # brak JWT/session auth
    permission_classes = []      # dostęp publiczny, ale weryfikacja tokenem

    def post(self, request):
        # 1️⃣ Weryfikacja tokena
        token = request.headers.get("X-Furgonetka-Token")
        if not token or token != settings.FURGO_WEBHOOK_TOKEN:
            return Response({"detail": "Invalid token"}, status=status.HTTP_403_FORBIDDEN)

        # 2️⃣ Parsowanie i logowanie całego payloadu
        payload = request.data
        logger.info("Furgonetka webhook received: %s", payload)

        # 3️⃣ Obsłuż różne typy eventów
        #    np. payload może zawierać `eventType` i `data`
        event = payload.get("eventType")
        data = payload.get("data", {})

        if event == "SHIPMENT_STATUS_CHANGED":
            # przykładowa obsługa: aktualizuj status w bazie
            shipment_id = data.get("shipmentId")
            new_status  = data.get("status")
            # OrderShipment to Twój model, możesz mieć własny
            from orders.models import OrderShipment
            try:
                os = OrderShipment.objects.get(external_id=shipment_id)
                os.status = new_status
                os.save(update_fields=["status"])
            except OrderShipment.DoesNotExist:
                logger.warning("Unknown shipment in webhook: %s", shipment_id)

        # inne eventy: SHIPMENT_CREATED, DELIVERY_ATTEMPT, itp.

        # 4️⃣ Zwróć 200 OK
        return Response({"ok": True}, status=status.HTTP_200_OK)
