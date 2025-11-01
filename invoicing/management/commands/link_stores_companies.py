# invoicing/management/commands/link_stores_companies.py
from django.core.management.base import BaseCommand
from products.models import Store
from invoicing.models import Company

class Command(BaseCommand):
    help = "Łączy istniejące Store z Company lub tworzy nowe."

    def handle(self, *args, **options):
        created, linked = 0, 0

        for store in Store.objects.all():
            # --- sprawdź, czy już ma firmę ---
            try:
                store.company        # reverse OneToOne
                continue             # ← nic nie robimy
            except Company.DoesNotExist:
                pass                 # brak powiązania – lecimy dalej

            # --- znajdź wolną firmę ownera ---
            company = (
                Company.objects
                .filter(owner=store.owner, store__isnull=True)
                .first()
            )

            if company:
                company.store = store
                company.save(update_fields=["store"])
                linked += 1
            else:
                Company.objects.create(
                    owner  = store.owner,
                    store  = store,
                    name   = store.name,
                    tax_id = "",
                    street = "",
                    zip    = "",
                    city   = "",
                )
                created += 1

        self.stdout.write(
            self.style.SUCCESS(f"Gotowe! utworzono={created}, podpięto={linked}")
        )
