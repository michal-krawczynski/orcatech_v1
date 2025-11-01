from django.db import models
from django.utils.text import slugify

class Service(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField()
    details = models.TextField(blank=True, help_text="Szczegółowy opis usługi")
    icon = models.CharField(max_length=100, help_text="Nazwa klasy ikony z FontAwesome lub ścieżka do ikony")
    image = models.ImageField(upload_to='service_images/', blank=True, null=True, help_text="Obrazek reprezentujący usługę")
    features = models.JSONField(blank=True, null=True, help_text="Lista kluczowych cech usługi w formacie JSON")
    created_at = models.DateTimeField(auto_now_add=True)
    slug = models.SlugField(unique=True, blank=True, help_text="Unikalny slug dla URL")

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name
