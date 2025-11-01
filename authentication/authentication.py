# authentication/authentication.py
from django.conf import settings
from rest_framework_simplejwt.authentication import JWTAuthentication
from django.contrib.auth import get_user_model

User = get_user_model()

class KeycloakJWTAuthentication(JWTAuthentication):
    """
    Rozszerzamy JWTAuthentication tak, żeby przy nieistniejącym email
    zakładać automatycznie użytkownika.
    """

    def get_user(self, validated_token):
        email = validated_token[settings.SIMPLE_JWT["USER_ID_CLAIM"]]
        user, _ = User.objects.get_or_create(email=email)  # ← tylko email
        return user
