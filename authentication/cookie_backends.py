# authentication.py

import logging
from functools import lru_cache
from typing import Optional, Tuple

import jwt
import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request

User = get_user_model()
logger = logging.getLogger(__name__)


def _payload_to_user(payload: dict) -> User:
    email = payload.get("email") or payload.get("preferred_username")
    if not email:
        raise AuthenticationFailed("No email in token")
    user, _ = User.objects.get_or_create(email=email)
    roles = payload.get("realm_access", {}).get("roles", [])
    if "admin" in roles and not user.is_staff:
        user.is_staff = True
        user.save(update_fields=["is_staff"])
    return user


class KeycloakTokenAuthentication(BaseAuthentication):
    def authenticate(self, request: Request) -> Optional[Tuple[User, str]]:
        # pobierz token z headera lub ciasteczka
        auth = request.META.get("HTTP_AUTHORIZATION", "")
        token = auth.split(" ", 1)[1] if auth.lower().startswith("bearer ") else request.COOKIES.get("kc_access")
        if not token:
            return None

        try:
            kid = jwt.get_unverified_header(token)["kid"]
            public_key = self._get_public_key_for_kid(kid)
            payload = jwt.decode(
                token,
                key=public_key,
                algorithms=["RS256"],
                audience=settings.KEYCLOAK["AUDIENCE"],
                issuer=f"{settings.KEYCLOAK['SERVER_URL'].rstrip('/')}/realms/{settings.KEYCLOAK['REALM']}",
                options={"verify_exp": False},  # ← wyłączamy exp-check
            )
        except jwt.InvalidTokenError as e:
            logger.warning("Keycloak token invalid: %s", e)
            raise AuthenticationFailed("Invalid or expired token")

        user = _payload_to_user(payload)
        return user, token

    @staticmethod
    @lru_cache(maxsize=16)
    def _get_public_key_for_kid(kid: str):
        cfg = settings.KEYCLOAK
        jwks_url = f"{cfg['SERVER_URL'].rstrip('/')}/realms/{cfg['REALM']}/protocol/openid-connect/certs"
        resp = requests.get(jwks_url, timeout=5)
        resp.raise_for_status()
        for jwk in resp.json().get("keys", []):
            if jwk.get("kid") == kid:
                return jwt.algorithms.RSAAlgorithm.from_jwk(jwk)
        raise AuthenticationFailed(f"Public key for kid {kid} not found")
