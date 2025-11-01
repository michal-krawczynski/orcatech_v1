from django.db import models
from django.contrib.auth import get_user_model
from django.db.models import JSONField
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.core.files.base import ContentFile
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont
import logging
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from decouple import config

from configurator_products.models import ConfigurationOption, ConfiguratorProduct

import treepoem

User = get_user_model()



class OrderStatus(models.Model):
    status = models.CharField(max_length=100)

    def __str__(self):
        return self.status


class ConfiguratorOrder(models.Model):
    product = models.ForeignKey(ConfiguratorProduct, on_delete=models.CASCADE, related_name="orders")
    total_price_netto = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_price_brutto = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    # JSON z wymiarami
    dimensions = JSONField(blank=True, null=True, help_text="Dane wymiarów w formacie JSON")

    # Numer seryjny, barcode, inne pola...
    serial_number = models.CharField(max_length=20, unique=True, blank=True, null=True)
    barcode_image = models.ImageField(upload_to='barcodes/', blank=True, null=True)

    def __str__(self):
        return f"Order #{self.id} - {self.product.name}"


class SelectedOption(models.Model):
    order = models.ForeignKey(ConfiguratorOrder, on_delete=models.CASCADE, related_name="selected_options")
    option = models.ForeignKey(ConfigurationOption, on_delete=models.CASCADE)

    def __str__(self):
        return f"Order #{self.order.id} - Option: {self.option.name}"


@receiver(post_save, sender=ConfiguratorOrder)
def generate_serial_and_barcode_for_order(sender, instance, created, **kwargs):
    if created:
        # Generowanie unikalnego numeru seryjnego
        instance.serial_number = f"OR-{instance.id:06d}"

        # Generowanie kodu kreskowego
        barcode = treepoem.generate_barcode(
            barcode_type="code128",  # Rodzaj kodu kreskowego
            data=instance.serial_number
        )

        # Zmniejszanie wysokości kodu kreskowego o 1/4
        original_width, original_height = barcode.size
        new_height = int(original_height * 0.5)  # 75% pierwotnej wysokości
        barcode = barcode.resize((original_width, new_height), Image.LANCZOS)

        # Tworzenie czcionki dla numeru seryjnego (zwiększanie rozmiaru)
        font_size = 50  # Powiększony rozmiar czcionki
        try:
            font = ImageFont.truetype("arial.ttf", font_size)
        except IOError:
            font = ImageFont.load_default()

        # Obliczanie rozmiaru tekstu numeru seryjnego
        text_bbox = font.getbbox(instance.serial_number)
        text_width = text_bbox[2] - text_bbox[0]
        text_height = text_bbox[3] - text_bbox[1]

        # Tworzenie nowego obrazu z miejscem na tekst
        total_height = new_height + text_height + 10  # Dodanie miejsca na tekst
        image_with_text = Image.new("RGB", (original_width, total_height), "white")

        # Wstawianie kodu kreskowego do obrazu
        image_with_text.paste(barcode, (0, 0))

        # Rysowanie numeru seryjnego pod kodem kreskowym
        draw = ImageDraw.Draw(image_with_text)
        text_x = (original_width - text_width) // 2  # Wyśrodkowanie tekstu
        text_y = new_height + 5  # Pozycja tekstu poniżej kodu kreskowego
        draw.text((text_x, text_y), instance.serial_number, font=font, fill="black")

        # Zapisanie obrazu jako PNG
        buffer = BytesIO()
        image_with_text.save(buffer, format="PNG")
        instance.barcode_image.save(f"{instance.serial_number}.png", ContentFile(buffer.getvalue()), save=False)

        # Ponowne zapisanie instancji
        instance.save()

#
# @receiver(post_save, sender=ConfiguratorOrder)
# def send_order_confirmation_email(sender, instance, created, **kwargs):
#     """
#     Wysyła e-mail z potwierdzeniem zamówienia, tłumaczony na język wybrany przez użytkownika.
#     """
#     if created:
#
#
#
#         # Tytuł wiadomości, przetłumaczony na wybrany język
#         subject = 'Potwierdzenie zamówienia'
#
#         try:
#             # Tłumaczenie danych zamówienia
#             translated_order = {
#                 'product_name': instance.product.name,
#                 'status': instance.status.name if instance.status else "Brak statusu",
#                 'dimensions': f"{instance.x} x {instance.y} x {instance.z}" if instance.x else "Nie podano",
#                 'total_price_brutto': f"{instance.total_price_brutto:.2f} PLN",
#                 'created_at': instance.created_at.strftime('%Y-%m-%d %H:%M'),
#                 'barcode_image': instance.barcode_image.url if instance.barcode_image else None,
#                 'serial_number': instance.serial_number or "N/A",
#             }
#
#             # Ustawienie domyślnego szablonu na angielski
#             template_path = 'emails/order_confirmation_email_pl.html',
#
#             # Renderowanie szablonu HTML
#             html_message = render_to_string(template_path, {'order': translated_order})
#
#             # Wysyłanie wiadomości e-mail
#             email = EmailMessage(
#                 subject=subject,
#                 body=html_message,
#                 from_email=config("EMAIL_HOST_USER"),
#                 to=[instance.client_email],
#             )
#             email.content_subtype = "html"  # Typ zawartości HTML
#             email.send()
#
#         except Exception as e:
#             # Logowanie błędów
#             logger = logging.getLogger(__name__)
#             logger.error(f"Error sending email for Order {instance.id}: {e}")
