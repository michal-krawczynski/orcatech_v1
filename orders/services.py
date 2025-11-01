# shipping/services.py
import base64
import hashlib
import logging

import time
from typing import Any, Dict, List

import requests
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

logger = logging.getLogger(__name__)




class TpayClient:
    """
    • MD5‑based legacy API (pojedyncze płatności)
    • OAuth2 Marketplace API (multi‑store / partner)
    """

    LEGACY_URL = "https://secure.tpay.com/tpay/merchant/api-registration/"

    # ścieżki (dołączane do BASE_URL lub BASE_URL_SANDBOX)
    OAUTH_PATH = "oauth/auth"  # token (client credentials)
    RECIPIENT_PATH = "marketplace/v1/recipient/create"
    TRANS_CREATE_PATH = "marketplace/v1/transaction"
    ACCOUNT_PATH = "v1/accounts/merchant"
    POS_PATH = "accounts/pos"

    def __init__(self) -> None:
        self._load_settings()
        self._token: str | None = None
        self._token_expires: float = 0.0

    # ------------------------------------------------------------------ public
    def list_pos(self) -> list[dict]:
        """
        Zwraca listę aktywnych POS-ów konta partnera.
        """
        r = requests.get(
            self._url(self.POS_PATH),
            headers=self._headers(),
            timeout=10,
        )
        self._raise_with_details(r)
        return r.json().get("data", [])
    # -------- LEGACY (jednosklepowy)
    def register_transaction(self, order) -> str:
        amount = int(order.total_price_gross * 100)  # grosze
        crc = str(order.id)

        payload = {
            "id": self.merchant_id,
            "amount": amount,
            "crc": crc,
            "desc": f"Order #{order.id}",
            "control": crc,
            "email": order.shipping_address.email,
            "URL": settings.TPAY_RETURN_URL,
            "URLC": settings.TPAY_CALLBACK_URL,
            "md5sum": self._generate_md5(self.merchant_id, amount, crc),
        }

        r = requests.post(self.LEGACY_URL, data=payload, timeout=15)
        self._raise_with_details(r)
        return r.json()["url"]

    # -------- MARKETPLACE
    def create_account(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """POST /v1/accounts/merchant – zwraca pełny JSON z data.id."""
        url = self._url(self.ACCOUNT_PATH)
        logger.debug("Tpay /accounts payload: %s", payload)
        r = requests.post(url, json=payload, headers=self._headers(), timeout=15)
        self._raise_with_details(r)
        return r.json()

    def create_recipient(self, *, name: str, iban: str, email: str | None = None, nip: str | None = None) -> str:
        body = {"name": name, "recipientAccount": iban}
        if email:
            body["email"] = email
        if nip:
            body["taxId"] = nip

        r = requests.post(
            self._url("/marketplace/recipient/v1/create/"),
            json=body,
            headers=self._headers(),
            timeout=15
        )
        self._raise_with_details(r)
        return r.json()["recipientAccount"]



    # ------------------------------------------------------------------ helpers

    def _load_settings(self) -> None:
        try:
            self.merchant_id = settings.TPAY_MERCHANT_ID
            self.secret = settings.TPAY_SECRET_KEY
            # self.client_id = settings.TPAY_OPENAPI_CLIENT_ID
            self.client_id = "01JSYPT0N75NWXJ92S6864DRPN-01JVSPBM2XQ1Q0P9QS0DHF7G9H"
            # self.client_secret = settings.TPAY_OPENAPI_CLIENT_SECRET
            self.client_secret = "86d8bcf84685afdf90e191eab9e0dd129c08e641eebc1687dbed3a131045a39b"
            self.use_sandbox = getattr(settings, "TPAY_USE_SANDBOX", False)
        except AttributeError as e:
            raise ImproperlyConfigured("Brak wymaganych ustawień Tpay_* w settings.py") from e

        self.BASE_URL = "https://openapi.sandbox.tpay.com/"

    def _url(self, path: str) -> str:
        return f"{self.BASE_URL}{path.lstrip('/')}"

    # ------------- token
    def _headers(self) -> Dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self._get_token()}",
            "Content-Type": "application/json",
        }
        if self.use_sandbox:
            headers["Sandbox"] = "1"  # <‑ kluczowy nagłówek
        return headers

    def _get_token(self) -> str:
        now = time.time()
        if self._token and now < self._token_expires - 60:
            return self._token

        url = "https://openapi.sandbox.tpay.com/oauth/auth" if self.use_sandbox else "https://openapi.tpay.com/oauth/auth"
        headers = {
            "Content-Type": "application/json"
        }
        if self.use_sandbox:
            headers["Sandbox"] = "1"

        body = {
            "client_id": self.client_id,
            "client_secret": self.client_secret
        }

        r = requests.post(
            url,
            json=body,
            headers=headers,
            timeout=10
        )
        self._raise_with_details(r)
        data = r.json()
        self._token = data["access_token"]
        self._token_expires = now + data.get("expires_in", 3600)
        return self._token

    # ------------- legacy md5
    @staticmethod
    def _generate_md5(id_: str | int, amount: int, crc: str) -> str:
        s = f"{id_}{amount}{crc}{settings.TPAY_SECRET_KEY}"
        return hashlib.md5(s.encode()).hexdigest()

    # ------------- misc
    @staticmethod
    def _raise_with_details(r: requests.Response) -> None:
        """
        Zgłasza błąd HTTP razem z treścią odpowiedzi (JSON lub raw text).
        """
        try:
            r.raise_for_status()
        except requests.HTTPError as e:
            try:
                err = r.json()
            except ValueError:
                err = r.text
            logger.error("Tpay HTTP %s: %s", r.status_code, err)
            raise RuntimeError(f"Tpay API error {r.status_code}: {err}") from e

    # ------------- legacy callback
    def verify_legacy_callback(self, data: Dict[str, str]) -> bool:
        required = ["id", "operation_nr", "operation_date", "order_crc", "md5sum", "amount"]
        if not all(k in data for k in required):
            return False
        s = (
            f"{data['id']}{data['operation_nr']}{data['operation_date']}"
            f"{data['order_crc']}{data['amount']}{self.secret}"
        )
        return hashlib.md5(s.encode()).hexdigest() == data["md5sum"]

        # alias – przekierowuje na create_recipient

    def create_subaccount(self, name: str, recipient_account: str,
                          email: str | None = None, nip: str | None = None) -> str:
        """
        Zostawiasz starą nazwę, żeby nie ruszać całej domenowej logiki Store.
        """
        return self.create_recipient(
            name=name,
            iban=recipient_account,
            email=email,
            nip=nip
        )

    def build_account_payload(self, store) -> dict:
        """
        Buduje payload pod /v1/accounts/merchant, tworząc 3 wpisy address:
        - jeden isMain,
        - jeden isCorrespondence,
        - jeden isInvoice.
        """
        from products.models import PersonRole

        def _clean(o):
            if isinstance(o, dict):
                return {k: _clean(v) for k, v in o.items() if v not in (None, "", [], {})}
            if isinstance(o, list):
                return [_clean(v) for v in o]
            return o

        # categoryId jako int
        raw_cat = store.category_id
        cat_id = int(raw_cat if not isinstance(raw_cat, dict) else raw_cat.get("id"))

        # weź pierwszy adres (zakładamy, że zawsze jest przynajmniej jeden)
        a = store.addresses.first()
        if not a:
            raise ValueError("Musisz mieć przynajmniej jeden adres w store.addresses")

        # podstawowe dane adresowe
        base = {
            "friendlyName": store.name,
            "name": store.name,
            "street": a.street,
            "houseNumber": a.house_number,
            "roomNumber": a.room_number,
            "postalCode": a.zip,
            "city": a.city,
            "phone": store.phone_number,
            "country": a.country_code or "PL",
        }

        # generujemy trzy wpisy z trzema różnymi flagami
        addresses_payload = []
        for flag in ("isMain", "isCorrespondence", "isInvoice"):
            entry = base.copy()
            entry["isMain"] = (flag == "isMain")
            entry["isCorrespondence"] = (flag == "isCorrespondence")
            entry["isInvoice"] = (flag == "isInvoice")
            addresses_payload.append(entry)

        payload = {
            "offerCode": store.offer_code,
            "email": store.email,
            "merchantApiConsent": store.merchant_api_consent,
            "notifyByEmail": store.notify_by_email,
            "taxId": store.tax_id,
            "krs": store.krs,
            "legalForm": store.legal_form,
            "categoryId": cat_id,
            "website": [
                {
                    "name": w.name,
                    "friendlyName": w.friendly_name,
                    "description": w.description,
                    "url": w.url,
                }
                for w in store.websites.all()
            ],
            "address": addresses_payload,
            "person": [
                {
                    "name": p.first_name,
                    "surname": p.last_name,
                    "isRepresentative": p.role == PersonRole.DIRECTOR,
                    "isContactPerson": p.role == PersonRole.OWNER,
                    "contact": [
                        {"type": c["type"], "contact": c["contact"]}
                        for c in getattr(p, "contacts_json", [])
                    ],
                }
                for p in store.people.all()
            ],
        }

        return _clean(payload)

    def register_marketplace_transaction(
            self,
            *,
            title: str,
            hidden_description: str,
            billing_email: str,
            pos_id: str,
            child_tx: list[dict],  # <─ już przygotowane childTransactions
    ) -> dict[str, str]:
        """
        child_tx = [
            {
                "amount": 12345,                 # grosze!
                "description": "Dętki i opony",
                "merchant": {"id": "01G6WAPZF..."},
                "products": [
                    {
                        "name": "Dętka 28\"",
                        "externalId": "SKU-123",
                        "quantity": 2,
                        "unitPrice": 3000        # grosze
                    },
                    ...
                ]
            }, ...
        ]
        """
        body = {
            "currency": "PLN",
            "description": title[:255],
            "hiddenDescription": hidden_description[:255],
            "languageCode": "PL",
            "pos": {"id": pos_id},
            "billingAddress": {
                "email": billing_email,
            },
            "childTransactions": child_tx,
            "transactionCallbacks": [
                {"type": 1, "value": settings.TPAY_RETURN_URL},  # redirect klienta
                {"type": 3, "url": settings.TPAY_WEBHOOK_URL},  # webhook
            ],
        }

        url = self._url(self.TRANS_CREATE_PATH)
        r = requests.post(url, json=body, headers=self._headers(),
                          timeout=(5, 30))
        self._raise_with_details(r)
        j = r.json()
        return {
            "transaction_id": j["transactionId"],
            "payment_url": j["transactionPaymentUrl"],
        }

    # Weryfikacja JWS dla marketplace powiadomień powinna być zaimplementowana w webhook view



class FurgonetkaAPI:
    def __init__(self):
        token = base64.b64encode(
            f"{settings.FURGO_APP_ID}:{settings.FURGO_APP_SECRET}".encode()
        ).decode()
        self.headers = {
            "Authorization": f"Basic {token}",
            "Content-Type": "application/json"
        }
        self.base = settings.FURGO_BASE_URL  # sandbox / prod

    def create_shipment(self, payload: dict) -> dict:
        r = requests.post(
            f"{self.base}/shipments",
            headers=self.headers,
            json=payload,
            timeout=15
        )
        r.raise_for_status()
        return r.json()
