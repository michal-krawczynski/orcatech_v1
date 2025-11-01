from django.urls import path

from authentication.views import RegisterView, ProxyLoginView, RefreshCookieView, AuthStatusView, \
    SocialLoginRedirectView, SocialLoginCallbackView, SessionInfoView

urlpatterns = [
    path('register/', RegisterView.as_view(), name='register'),
    path('login/', ProxyLoginView.as_view(), name='proxy-login'),
    path("refresh/", RefreshCookieView.as_view(), name="kc-refresh"),
    path("status/", AuthStatusView.as_view(), name="auth-status"),
    path('login/<str:provider>/', SocialLoginRedirectView.as_view(), name='social_redirect'),
    path('session/', SessionInfoView.as_view()),
]
