from rest_framework_simplejwt.tokens import AccessToken as SimpleAccessToken

class KeycloakAccessToken(SimpleAccessToken):
    """
    Współpracuje z Keycloak, który w polu "typ" zwraca "Bearer"
    zamiast domyślnego "access".
    """
    token_type = "Bearer"
    token_type_claim = "typ"