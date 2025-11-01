from django.db import models

from stores.models import Store


class Reason(models.Model):
    title = models.CharField(max_length=255)
    description = models.TextField()
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name='reasons', null=True, blank=True)

    def __str__(self):
        return self.title