# models.py

from django.db import models
from django.contrib.auth import get_user_model

from stores.models import Store

User = get_user_model()


class Portfolio(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField()
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='portfolios', blank=True, null=True)  # Dodany autor
    main_image = models.ImageField(upload_to='portfolio_main_images/', null=True, blank=True)  # Dodane główne zdjęcie
    created_at = models.DateTimeField(auto_now_add=True)
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name='portfolios', null=True,
                              blank=True)

    def __str__(self):
        return self.title


class GalleryImage(models.Model):
    portfolio = models.ForeignKey(Portfolio, related_name='images', on_delete=models.CASCADE)
    image = models.ImageField(upload_to='portfolio_images/')
    caption = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return f"Image for {self.portfolio.title}"
