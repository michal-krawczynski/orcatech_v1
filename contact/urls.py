from django.urls import path
from .views import (
    ContactSubmissionListView,
    ContactSubmissionDetailView,
    ContactCommentCreateView,
    ContactView,
    UpdateContactStatusView,
)

urlpatterns = [
    # Formularz kontaktowy (publiczny)
    path("submit/", ContactView.as_view(), name="contact-submit"),

    # Lista i szczegóły zgłoszeń (wymaga zalogowania)
    path("submissions/", ContactSubmissionListView.as_view(), name="contact-submission-list"),
    path("submissions/<int:pk>/", ContactSubmissionDetailView.as_view(), name="contact-submission-detail"),

    # Dodawanie komentarzy do zgłoszenia
    path("submissions/<int:pk>/comments/", ContactCommentCreateView.as_view(), name="contact-comment-create"),

    # Aktualizacja statusu zgłoszenia
    path("submissions/<int:pk>/status/", UpdateContactStatusView.as_view(), name="update-contact-status"),
]
