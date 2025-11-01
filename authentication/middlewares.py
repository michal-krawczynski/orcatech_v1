import logging
from types import SimpleNamespace

import jwt
import requests
from django.contrib.auth.models import AnonymousUser
from decouple import config
from django.core.cache import cache

from backend import settings

log = logging.getLogger(__name__)

class KeycloakAuthenticationMiddleware:
    """
    - czyta ciasteczko `kc_access`
    - zweryfikuje sygnaturę + aud/iss
    - ustawia request.user (SimpleNamespace) lub AnonymousUser
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.cfg = settings.KEYCLOAK
        self.jwks_url = (
            f"{self.cfg['SERVER_URL']}/realms/{self.cfg['REALM']}"
            "/protocol/openid-connect/certs"
        )

    # ------------------------------------------------------------ helpers --
    def _get_pubkey(self, kid: str):
        """pobiera (z cache) klucz publiczny po KID"""
        cache_key = f"kc_pub_{kid}"
        pub_key = cache.get(cache_key)
        if pub_key:
            return pub_key

        jwks = requests.get(self.jwks_url, timeout=5).json()
        for k in jwks["keys"]:
            if k["kid"] == kid:
                pub_key = jwt.algorithms.RSAAlgorithm.from_jwk(k)
                cache.set(cache_key, pub_key, 24 * 3600)   # 24 h
                return pub_key
        raise ValueError("Public key for kid not found")

    def _build_user(self, payload):
        return SimpleNamespace(
            is_authenticated=True,
            username = payload.get("preferred_username"),
            email    = payload.get("email"),
            id       = payload.get("sub"),
            roles    = payload.get("realm_access", {}).get("roles", []),
            is_staff = "admin" in payload.get("realm_access", {}).get("roles", []),
            has_perm = lambda self, perm: False,   # minimal stub
        )

    # -------------------------------------------------------------- call --
    def __call__(self, request):
        if request.path.startswith("/admin/"):
            return self.get_response(request)
        token = request.COOKIES.get("kc_access")
        if not token:
            request.user = AnonymousUser()
            return self.get_response(request)

        try:
            kid = jwt.get_unverified_header(token)["kid"]
            pub = self._get_pubkey(kid)

            payload = jwt.decode(
                token,
                key=pub,
                algorithms=["RS256"],
                audience=self.cfg["AUDIENCE"],
                issuer=f"{self.cfg['SERVER_URL']}/realms/{self.cfg['REALM']}",
                options={"verify_exp": True}
            )
            request.user = self._build_user(payload)

        except jwt.ExpiredSignatureError:
            log.info("Keycloak token expired")
            request.user = AnonymousUser()
        except Exception as exc:
            log.warning("Keycloak auth error: %s", exc)
            request.user = AnonymousUser()

        return self.get_response(request)
