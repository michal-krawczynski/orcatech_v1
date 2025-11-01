import time
from urllib.parse import urlencode

import jwt
import requests
from decouple import config
from django.http import JsonResponse, HttpResponseRedirect
from django.urls import reverse
from keycloak import KeycloakAdmin, KeycloakGetError
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from backend import settings
from .cookie_backends import KeycloakTokenAuthentication
from .models import KeycloakUser
from .serializers import RegisterSerializer, LoginSerializer

# 1) Konfigurujemy klienta Keycloak raz na moduł
keycloak_admin = KeycloakAdmin(
    server_url=config('KEYCLOAK_SERVER_WITH_SLASH'),
    realm_name=config('KEYCLOAK_REALM'),
    client_id=config('KEYCLOAK_BACKEND_ID'),
    client_secret_key=config('KEYCLOAK_BACKEND_SECRET'),
    # username=settings.KEYCLOAK["USERNAME"],
    # password=settings.KEYCLOAK["PASSWORD"],
    verify=True
)


class RegisterView(APIView):
    authentication_classes, permission_classes = [], []

    def post(self, request):
        ser = RegisterSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data

        # ---------- 1) Payload ----------
        payload = {
            "username":  d["email"],          # Keycloak wymaga 'username'
            "email":     d["email"],
            "firstName": d["first_name"],
            "lastName":  d["last_name"],
            "enabled":   True,
            "attributes": {
                "phone":        d.get("phone", ""),
                "address":      d["address"],
                "city":         d["city"],
                "postal_code":  d["postal_code"],
                "country":      d["country"],
                "nip":          d.get("nip", ""),
            },
            # nie ustawiamy credentials tutaj
        }

        try:
            # ---------- 2) create_user ----------
            kc_id = keycloak_admin.create_user(payload)   # zwraca UUID
            # ---------- 3) set password ----------
            keycloak_admin.set_user_password(
                user_id=kc_id,
                password=d["password"],
                temporary=False
            )
        except KeycloakGetError as exc:
            return Response(
                {"message": f"Keycloak error: {exc.response_body.decode()}"},
                status=exc.response_code
            )

        # ---------- 4) lokalny zapis (opcjonalnie) ----------
        KeycloakUser.objects.create(keycloak_id=kc_id, email=d["email"])

        return Response(
            {"message": "Użytkownik zarejestrowany."},
            status=status.HTTP_201_CREATED
        )


from django.conf import settings
from django.http import JsonResponse, HttpResponseRedirect
from django.urls import reverse
from rest_framework.views import APIView
from rest_framework import status
import requests
import jwt
import time
from urllib.parse import urlencode

# 1) Existing password-proxy login view
class ProxyLoginView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        ser = LoginSerializer(data=request.data)
        ser.is_valid(raise_exception=True)

        username = ser.validated_data["username"]
        password = ser.validated_data["password"]

        server_url = settings.KEYCLOAK["SERVER_URL"].rstrip("/")
        realm = settings.KEYCLOAK["REALM"]
        token_url = f"{server_url}/realms/{realm}/protocol/openid-connect/token"

        resp = requests.post(
            token_url,
            data={
                "grant_type": "password",
                "client_id": settings.KEYCLOAK_BACKEND_ID,
                "client_secret": settings.KEYCLOAK_BACKEND_SECRET,
                "username": username,
                "password": password,
            },
            timeout=10,
        )
        if resp.status_code != 200:
            return JsonResponse({"detail": "Invalid credentials"}, status=resp.status_code)

        data = resp.json()
        access_token = data.get("access_token")
        refresh_token = data.get("refresh_token")
        decoded = jwt.decode(access_token, options={"verify_signature": False})
        expires_in = decoded.get("exp", int(time.time())) - int(time.time())
        refresh_expires = data.get("refresh_expires_in", 30 * 60)

        response = JsonResponse({
            "access_token": access_token,
            "refresh_token": refresh_token,
            "expires_in": expires_in,
        }, status=200)

        for name, token, ttl in [("kc_access", access_token, expires_in), ("kc_refresh", refresh_token, refresh_expires)]:
            response.set_cookie(
                name,
                token,
                max_age=ttl,
                httponly=True,
                secure=not settings.DEBUG,
                samesite="Lax",
                domain=getattr(settings, "SESSION_COOKIE_DOMAIN", None),
            )
        return response


# 2) Redirect to Keycloak for social login (Google/Facebook)
class SocialLoginRedirectView(APIView):
    authentication_classes = []
    permission_classes = []

    def get(self, request, provider: str):
        server_url = settings.KEYCLOAK["SERVER_URL"].rstrip("/")
        realm = settings.KEYCLOAK["REALM"]
        client_id = settings.KEYCLOAK_BACKEND_ID

        callback_path = reverse('social_callback', args=[provider])
        redirect_uri = request.build_absolute_uri(callback_path).replace("http:", "https:")

        auth_url = f"{server_url}/realms/{realm}/protocol/openid-connect/auth"
        params = {
            'client_id': client_id,
            'redirect_uri': redirect_uri,
            'response_type': 'code',
            'scope': 'openid email profile',
            'kc_idp_hint': provider,
            'prompt': 'select_account',
        }
        return HttpResponseRedirect(f"{auth_url}?{urlencode(params)}")



# 3) Handle Keycloak callback: exchange code for tokens
class SocialLoginCallbackView(APIView):
    authentication_classes = []
    permission_classes = []

    def get(self, request, provider: str):
        code = request.GET.get('code')
        if not code:
            return JsonResponse({'detail': 'Missing code parameter'}, status=400)

        callback_path = reverse('social_callback', args=[provider])
        redirect_uri = request.build_absolute_uri(callback_path).replace("http:", "https:")

        server_url = settings.KEYCLOAK["SERVER_URL"].rstrip("/")
        realm = settings.KEYCLOAK["REALM"]
        client_id = settings.KEYCLOAK_BACKEND_ID
        client_secret = settings.KEYCLOAK_BACKEND_SECRET

        token_url = f"{server_url}/realms/{realm}/protocol/openid-connect/token"
        resp = requests.post(
            token_url,
            data={
                'grant_type': 'authorization_code',
                'client_id': client_id,
                'client_secret': client_secret,
                'code': code,
                'redirect_uri': redirect_uri,
            },
            timeout=10,
        )
        if resp.status_code != 200:
            return JsonResponse({'detail': 'Failed to exchange code'}, status=resp.status_code)

        data = resp.json()
        access_token = data.get('access_token')
        refresh_token = data.get('refresh_token')
        decoded = jwt.decode(access_token, options={'verify_signature': False})
        expires_in = decoded.get('exp', int(time.time())) - int(time.time())
        refresh_expires = data.get('refresh_expires_in', 30 * 60)

        response = HttpResponseRedirect(settings.FRONTEND_URL + '/auth-accounts/callback')
        response.set_cookie('kc_access', access_token, max_age=expires_in, httponly=True, secure=not settings.DEBUG, samesite='Lax')
        response.set_cookie('kc_refresh', refresh_token, max_age=refresh_expires, httponly=True, secure=not settings.DEBUG, samesite='Lax')
        return response



class RefreshCookieView(APIView):
    """
    Odbiera refresh-token w ciastku `kc_refresh`, wymienia na nowy
    access-token i ustawia go w `kc_access` (HttpOnly).
    """
    authentication_classes = []  # publiczne – ma ciasteczka
    permission_classes = []

    def post(self, request):
        rt = request.COOKIES.get("kc_refresh")
        if not rt:
            return Response({"detail": "no-refresh"}, status=status.HTTP_401_UNAUTHORIZED)

        token_url = f"{config("KEYCLOAK_SERVER")}/realms/{config("KEYCLOAK_REALM")}/protocol/openid-connect/token"
        resp = requests.post(token_url, data={
            "grant_type": "refresh_token",
            "client_id": config("KEYCLOAK_BACKEND_ID"),
            "client_secret": config("KEYCLOAK_BACKEND_SECRET"),
            "refresh_token": rt,
        }, timeout=10)

        if resp.status_code != 200:
            return Response({"detail": "refresh-failed"}, status=status.HTTP_401_UNAUTHORIZED)

        data = resp.json()
        access = data["access_token"]
        exp = jwt.decode(access, options={"verify_signature": False})["exp"]
        max_age = exp - int(time.time())  # sekundy do wygaśnięcia

        res = Response({"status": "ok"})
        res.set_cookie(
            "kc_access", access,
            httponly=True, secure=True, samesite="Lax",
            max_age=max_age
        )
        return res


class AuthStatusView(APIView):
    """
    Zwraca:
      { "is_authenticated": true/false,
        "user_groups": ["admin", "seller"] }
    """
    permission_classes = [AllowAny]  # publiczny
    authentication_classes = [
        KeycloakTokenAuthentication,  # ciasteczko kc_access
        SessionAuthentication  # (dla /admin/)
    ]

    def get(self, request):
        if request.user and request.user.is_authenticated:
            return Response({
                "is_authenticated": True,
                "user_groups": list(getattr(request.user, "roles", []))  # z SimpleNamespace
                               or list(request.user.groups.values_list("name", flat=True))
            })
        return Response({"is_authenticated": False})

class SessionInfoView(APIView):
    authentication_classes = []
    permission_classes = []

    def get(self, request):
        access = request.COOKIES.get("kc_access")
        refresh = request.COOKIES.get("kc_refresh")

        if not access or not refresh:
            return JsonResponse({"detail": "Not authenticated"}, status=401)

        try:
            decoded = jwt.decode(access, options={"verify_signature": False})
        except Exception:
            return JsonResponse({"detail": "Invalid token"}, status=401)

        return JsonResponse({
            "access_token": access,
            "refresh_token": refresh,
        })
