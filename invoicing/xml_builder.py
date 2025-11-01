from decimal import Decimal             # precyzyjne kwoty
from lxml import etree
from django.utils import timezone

NS = "http://ksef.mf.gov.pl/wzorzec/2021/11/15"   # przykładowy production-like URI

def build_ksef_xml(invoice):
    """
    Minimalny, ale poprawny schemat FA(2) – zawiera pełne dane obu stron
    i wszystkie pozycje towarowe.
    """
    root = etree.Element("{%s}Invoice" % NS, nsmap={None: NS})

    # ----------------- nagłówek -----------------
    hdr = etree.SubElement(root, "Header")
    etree.SubElement(hdr, "Number").text = invoice.number
    etree.SubElement(hdr, "IssueDate").text = invoice.date_issue.isoformat()
    etree.SubElement(hdr, "SystemDate").text = timezone.now().isoformat()

    # ----------------- sprzedawca -----------------
    seller = etree.SubElement(root, "Seller")
    etree.SubElement(seller, "Name").text = invoice.company.name
    etree.SubElement(seller, "TaxID").text = invoice.company.tax_id
    etree.SubElement(seller, "Street").text = invoice.company.street
    etree.SubElement(seller, "PostalCode").text = invoice.company.zip
    etree.SubElement(seller, "City").text = invoice.company.city
    etree.SubElement(seller, "Country").text = invoice.company.country or "PL"

    # ----------------- nabywca -----------------
    buyer = etree.SubElement(root, "Buyer")
    etree.SubElement(buyer, "Name").text = invoice.client.name
    etree.SubElement(buyer, "TaxID").text = invoice.client.vat_id or ""
    etree.SubElement(buyer, "Street").text = invoice.client.street
    etree.SubElement(buyer, "PostalCode").text = invoice.client.zip
    etree.SubElement(buyer, "City").text = invoice.client.city
    etree.SubElement(buyer, "Country").text = invoice.client.country or "PL"

    # ----------------- pozycje -----------------
    items_el = etree.SubElement(root, "Items")
    for item in invoice.items.all():
        el = etree.SubElement(items_el, "Item")
        etree.SubElement(el, "Description").text = item.description
        etree.SubElement(el, "Qty").text = str(item.qty)
        etree.SubElement(el, "NetUnit").text = str(item.unit_net)
        etree.SubElement(el, "VATRate").text = str(item.vat_rate)

    return etree.tostring(root, pretty_print=True,
                          xml_declaration=True, encoding="utf-8")
