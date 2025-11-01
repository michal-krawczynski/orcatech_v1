from __future__ import absolute_import, unicode_literals
import os
from celery import Celery

# Ustawienia Django dla Celery
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.settings')

app = Celery('backend')

# Konfiguracja Celery z ustawień Django
app.config_from_object('django.conf:settings', namespace='CELERY')

# Automatyczne wykrywanie zadań
app.autodiscover_tasks()

@app.task(bind=True)
def debug_task(self):
    print(f'Request: {self.request!r}')
