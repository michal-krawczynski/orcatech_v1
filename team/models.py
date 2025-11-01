from django.db import models

from stores.models import Store


class TeamMember(models.Model):
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name='team_members', null=True,
                              blank=True)
    name = models.CharField(max_length=255)
    role = models.CharField(max_length=255)
    photo = models.ImageField(upload_to='team_photos/')

    # Nowe pola
    email = models.EmailField(max_length=255, blank=True, null=True)
    phone = models.CharField(max_length=20, blank=True, null=True)
    bio = models.TextField(blank=True, null=True, help_text="Krótki opis lub biogram członka zespołu")
    linkedin = models.URLField(blank=True, null=True)
    website = models.URLField(blank=True, null=True)

    def __str__(self):
        return self.name