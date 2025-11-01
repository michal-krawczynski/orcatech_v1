from datetime import date

def generate_invoice_number(company) -> str:
    """
    Format: 0001/06/2025  (kolejny/miesiąc/rok)
    Zwiększa company.sequence w sposób transakcyjny.
    """
    from django.db import transaction

    today = date.today()
    with transaction.atomic():
        company.sequence += 1
        company.save(update_fields=["sequence"])
        seq = str(company.sequence).zfill(4)
    return f"{seq}/{today.month:02}/{today.year}"