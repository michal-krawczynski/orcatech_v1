from django.db import models


class ContactSubmission(models.Model):
    STATUS_CHOICES = [
        ('new', 'Nowe'),
        ('responded', 'Odpowiedziane'),
        ('closed', 'Zamknięte'),
    ]

    name = models.CharField(max_length=255)
    email = models.EmailField()
    message = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='new')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Zgłoszenie od {self.name} ({self.email})"


class ContactComment(models.Model):
    contact_submission = models.ForeignKey(
        ContactSubmission, on_delete=models.CASCADE, related_name='comments'
    )
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Komentarz do zgłoszenia {self.contact_submission.id}"