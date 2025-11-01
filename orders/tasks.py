from celery import shared_task
from datetime import timedelta
from django.utils.timezone import now
from .models import Order, OrderStatus

@shared_task
def delete_unconfirmed_orders():
    """
    Usuwa zamówienia o statusie UNCONFIRMED, które są starsze niż 24 godziny.
    """
    cutoff_time = now() - timedelta(hours=24)
    deleted_count, _ = Order.objects.filter(
        status=OrderStatus.UNCONFIRMED,
        created_at__lt=cutoff_time
    ).delete()
    return f"Usunięto {deleted_count} niepotwierdzonych zamówień."