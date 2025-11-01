# invoicing/ksef_client.py
import requests
from django.conf import settings
from requests import Response


class KsefError(Exception):
    """Błąd zwrócony przez API KSeF."""


class KsefClient:
    """
    Minimalny klient KSeF sandbox (token + NIP).
    BASE = https://ksef-test.mf.gov.pl/api   ←  domyślne
    """

    def __init__(self):
        self.base = settings.KSEF_BASE.rstrip("/") if hasattr(settings, "KSEF_BASE") else "https://ksef-test.mf.gov.pl/api"
        self.nip: str = settings.KSEF_NIP            # 10 cyfr
        self.token: str = settings.KSEF_TOKEN        # wygenerowany w portalu testowym

    # ---------- helpers -------------------------------------------------
    def _hdr(self) -> dict:
        return {
            "X-Ksef-Token": self.token,
            "Content-Type": "application/xml",
        }

    def _check(self, resp: Response) -> None:
        if not resp.ok:
            raise KsefError(f"{resp.status_code}: {resp.text}")

    # ---------- public API ----------------------------------------------
    def send_invoice(self, xml_bytes: bytes) -> str:
        """
        Zwraca referenceNumber (UUID) przyjętej faktury.
        """
        url = f"{self.base}/common/online/Invoice/Send/{self.nip}"
        r = requests.post(url, data=xml_bytes, headers=self._hdr(), timeout=30)
        self._check(r)
        return r.json()["referenceNumber"]

    def get_status(self, reference: str) -> str:
        url = f"{self.base}/common/Status/{self.nip}/{reference}"
        r = requests.get(url, headers=self._hdr(), timeout=15)
        self._check(r)
        return r.json()["status"]
