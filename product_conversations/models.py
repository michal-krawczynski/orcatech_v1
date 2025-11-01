from django.conf import settings
from django.db import models
from rest_framework.exceptions import ValidationError

from stores.models import Store


class ProductInquiryThread(models.Model):
    product = models.ForeignKey('products.Product', on_delete=models.CASCADE, related_name='inquiry_threads')
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='product_inquiries')
    seller = models.ForeignKey(Store, on_delete=models.CASCADE, related_name='received_inquiries')
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Status(models.TextChoices):
        OPEN = 'open', 'Otwarte'
        CLOSED = 'closed', 'Zamknięte'

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['buyer', 'product'], name='unique_inquiry_per_user')
        ]

    def __str__(self):
        return f"{self.buyer.email} → {self.product.name[:20]}"

    @property
    def seller_user(self):
        return self.seller.owner


class ProductInquiryMessage(models.Model):
    thread = models.ForeignKey(ProductInquiryThread, on_delete=models.CASCADE, related_name='messages')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    body = models.TextField()
    attachment = models.FileField(upload_to='inquiry_attachments/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ['created_at']

    def clean(self):
        if self.author not in [self.thread.buyer, self.thread.seller.owner]:
            raise ValidationError("Author is not part of this thread")

    def __str__(self):
        return f"{self.author.email} @ {self.created_at}"


class SellerChatThread(models.Model):
    participants = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name='seller_chat_threads')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Wątek sprzedawców"
        verbose_name_plural = "Wątki sprzedawców"

    def __str__(self):
        return f"Wątek ID {self.id} – {', '.join([u.email for u in self.participants.all()])}"


class SellerChatMessage(models.Model):
    thread = models.ForeignKey(SellerChatThread, on_delete=models.CASCADE, related_name='messages')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    body = models.TextField()
    attachment = models.FileField(upload_to='seller_chat_attachments/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ['created_at']
        verbose_name = "Wiadomość sprzedawcy"
        verbose_name_plural = "Wiadomości sprzedawców"

    def clean(self):
        if not self.thread.participants.filter(pk=self.author.pk).exists():
            raise ValidationError("Author is not a participant of this thread")

    def __str__(self):
        return f"{self.author.email} @ {self.created_at}"


class SellerChatGroup(models.Model):
    name = models.CharField(max_length=100)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='created_groups'
    )
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name='seller_groups'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class SellerGroupMessage(models.Model):
    group = models.ForeignKey(
        SellerChatGroup,
        on_delete=models.CASCADE,
        related_name='messages'
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE
    )
    body = models.TextField()
    attachment = models.FileField(
        upload_to='seller_group_attachments/',
        blank=True, null=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    is_read_by = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name='read_group_messages',
        blank=True
    )

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"{self.author.email} in {self.group.name}"
