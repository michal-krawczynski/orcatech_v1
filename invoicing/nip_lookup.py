import requests
from django.conf import settings

class NipLookupError(Exception):
    pass

def lookup_nip(nip: str) -> dict:
    """
    Zwraca dict:
      { name, street, zip, city, vat_id }
    albo rzuca NipLookupError.
    """
    url = f"https://api.nip24.pl/api/lookup/{nip}"
    headers = {"Authorization": f"Token {settings.NIP24_API_KEY}"}
    r = requests.get(url, headers=headers, timeout=10)
    if r.status_code != 200:
        raise NipLookupError(r.text)
    data = r.json()
    return {
        "name":   data["companyName"],
        "street": data["street"],
        "zip":    data["zip"],
        "city":   data["city"],
        "vat_id": nip,
    }