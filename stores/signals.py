from django.db.models.signals import post_save
from django.dispatch import receiver

from stores.models import Store


@receiver(post_save, sender=Store)
def ensure_company_for_store(sender, instance, created, **kwargs):
    """
    Tworzy lub podpina Company do nowego Store.
    """
    from invoicing.models import Company   # noqa: WPS433  (lokalny import OK)

    try:
        instance.company          # już powiązany
        return
    except Company.DoesNotExist:
        pass

    company = (
        Company.objects
        .filter(owner=instance.owner, store__isnull=True)
        .first()
    )

    if company:
        company.store = instance
        company.save(update_fields=["store"])
    else:
        Company.objects.create(
            owner  = instance.owner,
            store  = instance,
            name   = instance.name,
            tax_id = "",
            street = "",
            zip    = "",
            city   = "",
        )
