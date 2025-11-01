"""
URL configuration for backend project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView

from authentication.views import SocialLoginCallbackView
from backend import settings

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/', include('authentication.urls')),  # Uwierzytelnianie
    path('api/auth-accounts/login/<str:provider>/callback/', SocialLoginCallbackView.as_view(), name='social_callback'),
    path('api/blog/', include('blog.urls')),  # Blog
    path('api/services/', include('services.urls')),  # Usługi
    path('api/portfolio/', include('portfolio.urls')),  # Portfolio
    path('api/contact/', include('contact.urls')),  # Kontakt
    path('api/why-us/', include('why_us.urls')),  # Dlaczego my
    path('api/faq/', include('faq.urls')),  # FAQ
    path('api/team/', include('team.urls')),  # Zespół
    path('api/technologies/', include('technologies.urls')),  # Technologie
    path('api/products/', include('products.urls')),  # Produkty
    path('api/orders/', include('orders.urls')),  # Zamówienia
    path('api-auth/', include('rest_framework.urls')),  # Panel logowania DRF
    path('api/forum/', include('forum.urls')),
    path('api/configurator/', include('configurator_financial.urls')),
    path('api/configurator/', include('configurator_products.urls')),
    path('api/configurator/', include('configurator_product_orders.urls')),
    path("api/invoicing/", include("invoicing.urls")),
    path("api/conversations/", include("product_conversations.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path('api/cart/', include('carts.urls')),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
