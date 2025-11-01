import io
from celery import shared_task
from .models import Invoice, KsefSubmission
from .utils import generate_invoice_number
from .ksef_client import KsefClient
from .xml_builder import build_ksef_xml  # zob. sekcja 4

@shared_task
def create_invoice_number(invoice_id):
    invoice = Invoice.objects.select_related("company").get(id=invoice_id)
    if not invoice.number:
        invoice.number = generate_invoice_number(invoice.company)
        invoice.save(update_fields=["number"])

@shared_task
def send_invoice_to_ksef(invoice_id):
    invoice = Invoice.objects.select_related("company", "client").prefetch_related("items").get(id=invoice_id)
    xml_bytes = build_ksef_xml(invoice)  # -> bytes
    ksef = KsefClient()
    reference = ksef.send_invoice(xml_bytes)
    KsefSubmission.objects.update_or_create(
        invoice=invoice,
        defaults={"ksef_reference": reference, "status": KsefSubmission.Status.SENT, "xml_payload": xml_bytes.decode()},
    )
    poll_ksef_status.apply_async(args=[invoice.id], countdown=30)

@shared_task(bind=True, max_retries=10, default_retry_delay=30)
def poll_ksef_status(self, invoice_id):
    submission = KsefSubmission.objects.select_related("invoice").get(invoice_id=invoice_id)
    ksef = KsefClient()
    status = ksef.get_status(submission.ksef_reference)
    submission.status = status
    submission.save(update_fields=["status"])
    if status == "PENDING":
        # retry until ACCEPTED/REJECTED (5 min max)
        raise self.retry()
