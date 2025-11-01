import json
import logging
import uuid
from decimal import Decimal, InvalidOperation
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import (
    IsAuthenticatedOrReadOnly,
    IsAuthenticated,
    IsAdminUser,
    AllowAny
)
from rest_framework import status

from backend import settings
from configurator_financial.models import ProductFinancial, FinancialRecord
from configurator_product_orders.models import ConfiguratorOrder, SelectedOption
from stores.models import Store
from .models import ConfiguratorProduct, ConfigurationStep, ConfigurationOption, ProductTypeConfig
from .serializers import ConfiguratorProductBaseSerializer, ConfiguratorProductSerializer

logger = logging.getLogger(__name__)


class CreateProductAPIView(APIView):
    """
    API do tworzenia nowego konfiguratora produktu i przypisywania go do wybranego sklepu (store).
    """
    permission_classes = [AllowAny]

    def post(self, request):
        # Oczekujemy w body JSON pola "store_id"
        store_id = request.data.get("store_id")
        if not store_id:
            return Response(
                {"error": "Musisz podać store_id, aby przypisać produkt do sklepu."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Pobieramy (lub 404) sklep o podanym ID
        store = get_object_or_404(Store, pk=store_id)
        # Sprawdź, czy user jest właścicielem lub managerem tego sklepu
        if store.owner != request.user:
            return Response({"error": "Brak uprawnień do sklepu."},
                            status=status.HTTP_403_FORBIDDEN)
        # Serializujemy pozostałe pola dla ConfiguratorProduct
        serializer = ConfiguratorProductBaseSerializer(data=request.data)
        if serializer.is_valid():
            # Zapis z nadpisaniem store:
            serializer.save(store=store)
            return Response(
                {"message": "Produkt został utworzony.", "product": serializer.data},
                status=status.HTTP_201_CREATED
            )

        return Response({"error": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)


class ProductListAPIView(APIView):
    """
    Lista produktów bez dynamicznego tłumaczenia.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.is_superuser:
            products = ConfiguratorProduct.objects.all().values(
                "id", "name", "description", "img"
            )
        else:
            products = ConfiguratorProduct.objects.filter(store__owner=request.user).values(
                "id", "name", "description", "img"
            )

        # Jeśli `img` jest polem plikowym, popraw URL do `MEDIA_URL`
        for product in products:
            if product["img"]:
                product["img"] = request.build_absolute_uri(
                    settings.MEDIA_URL + product["img"]
                )

        return Response(products, status=200)


class ProductConfigurationAPIView(APIView):
    """
    API View for fetching the configuration steps of a product with translations.
    Obsługuje scenariusz pobrania pierwszego kroku (gdy selected_options puste)
    lub kolejnego kroku na podstawie ostatniej wybranej opcji.
    """
    permission_classes = [AllowAny]

    def post(self, request, product_id):
        selected_options = request.data.get('selected_options', [])

        product = get_object_or_404(ConfiguratorProduct, pk=product_id)

        if not selected_options:
            # Pobierz pierwszy krok konfiguracji
            step = product.configuration_steps.first()
            if not step:
                return Response({"message": "No steps available for this product."},
                                status=status.HTTP_404_NOT_FOUND)
            return self._prepare_step_response(product, step)

        # Znajdź ostatnią wybraną opcję i pobierz jej next_step
        last_option_id = selected_options[-1]
        last_option = get_object_or_404(ConfigurationOption, id=last_option_id)
        next_step = last_option.next_step

        if next_step:
            return self._prepare_step_response(product, next_step)
        else:
            # Brak kolejnego kroku — konfiguracja zakończona
            return Response({"message": "Configuration completed."}, status=status.HTTP_200_OK)

    def _prepare_step_response(self, product, step):
        if not step:
            return Response({"message": "No further steps available."}, status=status.HTTP_200_OK)

        translated_product = {
            "id": product.id,
            "name": product.name,
            "description": product.description,
            "base_price": product.base_price,
        }
        step_data = {
            "id": step.id,
            "name": step.name,
            "description": step.description,
            "options": self._prepare_options(step.options.all()),
        }

        return Response({
            "product": translated_product,
            "step": step_data,
        }, status=status.HTTP_200_OK)

    def _prepare_options(self, options):
        options_data = []
        for option in options:
            financial_rec = option.financial_record if hasattr(option, 'financial_record') else None
            options_data.append({
                "id": option.id,
                "name": option.name,
                "img": option.img.url if option.img else None,
                "description": option.description,
                "next_step_id": option.next_step.id if option.next_step else None,
                "show_x": option.show_x,
                "show_y": option.show_y,
                "show_z": option.show_z,
                "financial_record": {
                    "net_price": financial_rec.net_price if financial_rec else None,
                    "gross_price": financial_rec.gross_price if financial_rec else None,
                } if financial_rec else None
            })
        return options_data


class CreateProductConfigurationAPIView(APIView):
    """
    API endpoint to create product configuration, including steps, options, costs, dependencies,
    and next_step relationships. Dodajemy generowanie ProductTypeConfig z JSON w standardzie docelowym.
    """
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    @transaction.atomic
    def post(self, request):
        product_id = request.data.get("product_id")
        if not product_id:
            return Response({"error": "Missing product_id."}, status=status.HTTP_400_BAD_REQUEST)

        product = get_object_or_404(ConfiguratorProduct, id=product_id)

        steps_data = self._extract_steps_data(request.data)
        if not steps_data:
            return Response({"error": "Missing configuration steps."}, status=status.HTTP_400_BAD_REQUEST)

        product_financial = self._create_product_financial(product)
        step_id_map, created_options = self._create_steps_and_options(request, steps_data, product)
        self._create_financial_records(created_options, product_financial)
        self._link_steps(step_id_map)

        # Gdy mamy już fizyczne obiekty w bazie, generujemy ProductTypeConfig
        self._generate_and_save_product_type_config(product, step_id_map, created_options)

        return Response({"message": "Product configuration created successfully."},
                        status=status.HTTP_201_CREATED)

    def _extract_steps_data(self, data):
        steps_data = []
        for key, value in data.items():
            if key.startswith("steps[") and key.endswith("]"):
                # Skip pliki
                if hasattr(value, 'read') or 'InMemoryUploadedFile' in str(type(value)):
                    continue
                try:
                    steps_data.append(json.loads(value))
                except json.JSONDecodeError:
                    raise ValueError(f"Invalid JSON format for {key}.")
        return steps_data

    def _create_product_financial(self, product):
        product_financial, _ = ProductFinancial.objects.get_or_create(product=product)
        return product_financial

    @transaction.atomic
    def _create_steps_and_options(self, request, steps_data, product):
        step_id_map = []
        created_options = {}

        for step_index, step_data in enumerate(steps_data):
            step_name = step_data.get("name")
            step_description = step_data.get("description", "")
            if not step_name:
                raise ValueError(f"Missing name for step {step_index + 1}.")

            step = ConfigurationStep.objects.create(
                product=product,
                name=step_name,
                description=step_description,
                order=step_index + 1,
            )
            step_id_map.append(step)
            created_options[step_index] = {}

            options_data = step_data.get("options", [])
            for option_index, option_data in enumerate(options_data):
                option = self._create_option(request, product, step, step_index, option_index, option_data)
                created_options[step_index][option_index] = option

            self._resolve_dependencies(options_data, step_index, created_options)

        return step_id_map, created_options

    def _create_option(self, request, product, step, step_index, option_index, option_data):
        file_field_name = f"steps[{step_index}][options][{option_index}][img]"
        image_file = request.FILES.get(file_field_name, None)
        calculate_m2 = option_data.get("calculate_m2", False)

        option = ConfigurationOption.objects.create(
            step=step,
            name=option_data.get("name", ""),
            description=option_data.get("description", ""),
            cost=option_data.get("cost", 0),
            margin=option_data.get("margin", 0.2),
            show_x=option_data.get("show_x", False),
            show_y=option_data.get("show_y", False),
            show_z=option_data.get("show_z", False),
            calculate_m2=calculate_m2,
            img=image_file if image_file else None,
        )
        return option

    def _resolve_dependencies(self, options_data, step_index, created_options):
        for option_index, option_data in enumerate(options_data):
            dependency_index = option_data.get("dependency")
            if dependency_index == "" or dependency_index is None:
                continue
            try:
                dependency_index = int(dependency_index)
                dependency_option = created_options.get(step_index - 1, {}).get(dependency_index)
                if not dependency_option:
                    raise ValueError(
                        f"Invalid dependency index {dependency_index} "
                        f"for option {option_index} in step {step_index}."
                    )
                current_option = created_options[step_index][option_index]
                current_option.dependencies.add(dependency_option)
            except (ValueError, KeyError):
                raise ValueError(f"Invalid dependency specified for option {option_index} in step {step_index}.")

    def _create_financial_records(self, created_options, product_financial):
        for step_index, step_options in created_options.items():
            for option_index, option in step_options.items():
                hierarchical_name = self._generate_hierarchical_name(option)
                financial_record, _ = FinancialRecord.objects.get_or_create(
                    component_type=ContentType.objects.get_for_model(option),
                    component_id=option.id,
                    defaults={"cost": option.cost, "margin": option.margin},
                )
                financial_record.name = hierarchical_name
                financial_record.save()
                product_financial.financial_records.add(financial_record)

    def _generate_hierarchical_name(self, option):
        hierarchy = []
        current_option = option
        while current_option:
            hierarchy.append(current_option.name)
            deps = current_option.dependencies.all()
            current_option = deps.first() if deps.exists() else None
        hierarchy.reverse()
        return " -> ".join(hierarchy)

    def _link_steps(self, step_id_map):
        for i, step in enumerate(step_id_map):
            if i > 0:
                step.previous_step = step_id_map[i - 1]
                step_id_map[i - 1].next_step = step
                step_id_map[i - 1].save()
            step.save()

    def _generate_and_save_product_type_config(self, product, step_id_map, created_options):
        """
        Generuje obiekt JSON 'config' dla ProductTypeConfig wg podanego standardu.
        Potem zapisuje go w ProductTypeConfig powiązanym z danym produktem.
        """
        # 1. Zbierz wszystkie flagi z opcji
        collected_flags = {
            "x": False,
            "y": False,
            "z": False,
            "calculate_m2": False
        }
        # Iterujemy po wszystkich krokach i opcjach, aby ustalić flagi
        for step_index, step in enumerate(step_id_map):
            step_options = created_options.get(step_index, {})
            for option in step_options.values():
                if getattr(option, 'show_x', False):
                    collected_flags["x"] = True
                if getattr(option, 'show_y', False):
                    collected_flags["y"] = True
                if getattr(option, 'show_z', False):
                    collected_flags["z"] = True
                if getattr(option, 'calculate_m2', False):
                    collected_flags["calculate_m2"] = True

        # 2. Zbuduj sekcję "dimensions" – dla każdej flagi, która się pojawia, dodajemy odpowiednie pole
        dimensions_data = []
        if collected_flags["x"]:
            dimensions_data.append({
                "key": "x",
                "label": "Długość",
                "type": "number",
                "required": True
            })
        if collected_flags["y"]:
            dimensions_data.append({
                "key": "y",
                "label": "Wysokość",
                "type": "number",
                "required": False
            })
        if collected_flags["z"]:
            dimensions_data.append({
                "key": "z",
                "label": "Głębokość",
                "type": "number",
                "required": False
            })

        # 3. Zbuduj sekcję "steps" – dla każdego kroku konfiguracji, generujemy listę opcji
        steps_json = []
        for step_index, step in enumerate(step_id_map):
            step_dict = {
                "name": step.name,
                "options": []
            }
            step_options = created_options.get(step_index, {})
            for option in step_options.values():
                dimension_flags = {}
                if getattr(option, 'show_x', False):
                    dimension_flags["x"] = True
                if getattr(option, 'show_y', False):
                    dimension_flags["y"] = True
                if getattr(option, 'show_z', False):
                    dimension_flags["z"] = True

                step_dict["options"].append({
                    "id": option.id,
                    "label": option.name,
                    "dimensionFlags": dimension_flags
                })
            steps_json.append(step_dict)

        # 4. Zbuduj końcowy obiekt konfiguracyjny
        config_data = {
            "dimensions": dimensions_data,
            "steps": steps_json,
            "flags": collected_flags
        }

        # 5. Zapisz konfigurację w ProductTypeConfig – zakładamy, że kluczujemy po product_id
        pt_config, _ = ProductTypeConfig.objects.get_or_create(product_id=product.id)
        pt_config.config = config_data
        pt_config.save()
        print(f"[INFO] ProductTypeConfig for product ID {product.id} updated with new config.")


class CreateDynamicOrderAPIView(APIView):
    """
    API do tworzenia zamówienia na podstawie dynamicznego produktu i wybranych opcji.
    Zwraca ID utworzonego zamówienia.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        product_id = request.data.get('product_id')
        selected_options = request.data.get('selected_options', [])

        if not product_id or not selected_options:
            return Response({"error": "Product ID and selected options are required."},
                            status=status.HTTP_400_BAD_REQUEST)

        product = get_object_or_404(ConfiguratorProduct, id=product_id)

        valid_options = ConfigurationOption.objects.filter(
            id__in=selected_options, step__product=product
        ).select_related('financial_record')

        if len(valid_options) != len(selected_options):
            return Response({"error": "Nieprawidłowe opcje konfiguracji."}, status=status.HTTP_400_BAD_REQUEST)

        # Kalkulacja cen
        base_price = Decimal(product.base_price)
        options_price = sum(opt.financial_record.net_price for opt in valid_options if opt.financial_record)
        total_price_netto = base_price + options_price
        total_price_brutto = total_price_netto * Decimal("1.23")  # VAT 23%

        # Tworzenie zamówienia (UWAGA: Order nie ma pola user by default, usuń lub dostosuj)
        order = ConfiguratorOrder.objects.create(
            # user=request.user,  # <= Usuń lub dodaj pole user w modelu Order, jeśli chcesz to przechowywać
            product=product,
            total_price_netto=total_price_netto,
            total_price_brutto=total_price_brutto,
        )

        # Zapisanie wybranych opcji
        for option in valid_options:
            SelectedOption.objects.create(order=order, option=option)

        return Response({"message": "Zamówienie zostało utworzone.", "order_id": order.id},
                        status=status.HTTP_201_CREATED)


class NextStepAPIView(APIView):
    """
    Obsługa przejścia do kolejnego kroku konfiguracji na podstawie wybranych opcji.
    """
    permission_classes = []

    def post(self, request, product_id):
        product = get_object_or_404(ConfiguratorProduct, pk=product_id)

        current_step_id = request.data.get('current_step_id')
        selected_option_ids = request.data.get('selected_options', [])

        if not current_step_id:
            return Response({"error": "current_step_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        current_step = get_object_or_404(ConfigurationStep, product=product, id=current_step_id)
        selected_options = ConfigurationOption.objects.filter(step=current_step, id__in=selected_option_ids)

        if not selected_options.exists():
            return Response({"error": "No valid options selected for the current step."},
                            status=status.HTTP_400_BAD_REQUEST)

        # Szukamy next_step — wszystkie wybrane opcje powinny prowadzić do tego samego
        next_steps = set(option.next_step for option in selected_options if option.next_step)

        if len(next_steps) > 1:
            return Response({"error": "Selected options lead to multiple next steps."},
                            status=status.HTTP_400_BAD_REQUEST)

        if not next_steps:
            # Brak next_step — konfiguracja zakończona
            return Response({"step": None}, status=status.HTTP_200_OK)

        next_step = next_steps.pop()

        # Filtrowanie opcji w następnym kroku po zależnościach
        filtered_options = ConfigurationOption.objects.filter(step=next_step).filter(
            Q(dependencies__isnull=True) | Q(dependencies__in=selected_options)
        ).distinct()

        return Response({
            "step": self._prepare_step_response(next_step, filtered_options)
        }, status=status.HTTP_200_OK)

    def _prepare_step_response(self, step, options_queryset):
        return {
            "id": step.id,
            "name": step.name,
            "description": step.description,
            "options": [self._prepare_option_response(opt) for opt in options_queryset]
        }

    def _prepare_option_response(self, option):
        fin = option.financial_record
        return {
            "id": option.id,
            "name": option.name,
            "description": option.description,
            "img": option.img.url if option.img else None,
            "next_step_id": option.next_step.id if option.next_step else None,
            "show_x": option.show_x,
            "show_y": option.show_y,
            "show_z": option.show_z,
            "calculate_m2": option.calculate_m2,
            "financial_record": {
                "net_price": round(fin.net_price, 2) if fin else None,
                "gross_price": round(fin.gross_price, 2) if fin else None,
            } if fin else None
        }



class PreviousStepAPIView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, product_id):
        product = get_object_or_404(ConfiguratorProduct, pk=product_id)

        current_step_id = request.data.get('current_step_id')
        if not current_step_id:
            return Response({"error": "current_step_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        current_step = get_object_or_404(ConfigurationStep, product=product, id=current_step_id)

        previous_step = current_step.previous_step
        if not previous_step:
            return Response({
                "product": self._prepare_translated_product(product),
                "step": None
            }, status=status.HTTP_200_OK)

        # Opcje tego kroku (z uwzględnieniem zależności, jeśli chcesz – lub wszystkie)
        options = ConfigurationOption.objects.filter(step=previous_step).distinct()

        return Response({
            "product": self._prepare_translated_product(product),
            "step": self._prepare_step_response(previous_step, options)
        }, status=status.HTTP_200_OK)

    def _prepare_translated_product(self, product):
        return {
            "id": product.id,
            "name": product.name,
            "description": product.description,
            "base_price": product.base_price,
        }

    def _prepare_step_response(self, step, options):
        return {
            "id": step.id,
            "name": step.name,
            "description": step.description,
            "options": self._prepare_options_with_substeps(options),
        }

    def _prepare_options_with_substeps(self, options):
        return [
            self._prepare_option_response(option)
            for option in options
        ]

    def _prepare_substeps(self, substeps):
        return [
            {
                "id": sub.id,
                "name": sub.name,
                "description": sub.description,
                "options": [
                    {
                        "id": opt.id,
                        "name": opt.name,
                        "cost": opt.cost,
                        "dependency": opt.dependency.id if opt.dependency else None,
                    } for opt in sub.options.all()
                ]
            }
            for sub in substeps
        ]

    def _prepare_option_response(self, option):
        fin = option.financial_record
        return {
            "id": option.id,
            "name": option.name,
            "description": option.description,
            "img": option.img.url if option.img else None,
            "next_step_id": option.next_step.id if option.next_step else None,
            "show_x": option.show_x,
            "show_y": option.show_y,
            "show_z": option.show_z,
            "calculate_m2": option.calculate_m2,
            "financial_record": {
                "net_price": round(fin.net_price, 2) if fin else None,
                "gross_price": round(fin.gross_price, 2) if fin else None,
            } if fin else None
        }




class FetchConfigurationDetailsAPIView(APIView):
    """
    Zwraca szczegóły wybranych opcji w formie {stepName, optionName},
    co przydaje się do podsumowania konfiguracji na froncie.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        product_id = request.data.get('productId')
        selected_options = request.data.get('selectedOptions', [])

        if not product_id or not selected_options:
            return Response({'error': 'Missing productId or selectedOptions'},
                            status=status.HTTP_400_BAD_REQUEST)

        options_details = []
        for opt_data in selected_options:
            step_id = opt_data.get('stepId')
            option_id = opt_data.get('optionId')

            option_instance = ConfigurationOption.objects.filter(
                id=option_id, step__id=step_id, step__product_id=product_id
            ).select_related('step').first()

            if option_instance:
                options_details.append({
                    'stepId': step_id,
                    'optionId': option_id,
                    'stepName': option_instance.step.name,
                    'optionName': option_instance.name,
                })

        return Response({'options': options_details}, status=status.HTTP_200_OK)


class ProductConfigurationStepsAPIView(APIView):
    """
    API zwracające wszystkie kroki konfiguracji dla danego produktu,
    wraz z opcjami i flagami wymiarów, plus flaga czy produkt wymaga wymiarów.
    """
    permission_classes = [AllowAny]

    def get(self, request, product_id):
        product = get_object_or_404(ConfiguratorProduct, id=product_id)
        steps = ConfigurationStep.objects.filter(product=product).order_by('order')

        steps_with_options = []
        product_has_dimension = False

        for step in steps:
            options = step.options.all()
            # Sprawdź, czy w tym kroku występują jakiekolwiek wymiarowe flagi
            has_dimensions = options.filter(
                Q(show_x=True) | Q(show_y=True) | Q(show_z=True)
            ).exists()

            if has_dimensions:
                product_has_dimension = True

            # Tworzymy słownik dla pojedynczego kroku
            step_data = {
                "id": step.id,
                "name": step.name,
                "description": step.description,
                "order": step.order,
                "has_dimensions": has_dimensions,
                "options": []
            }

            # Dodajemy do step_data listę opcji
            for option in options:
                fin_rec = option.financial_record
                step_data["options"].append({
                    "id": option.id,
                    "name": option.name,
                    "description": option.description,
                    "img": option.img.url if option.img else None,
                    "next_step": option.next_step.id if option.next_step else None,
                    "show_x": option.show_x,
                    "show_y": option.show_y,
                    "show_z": option.show_z,
                    "calculate_m2": option.calculate_m2,
                    "financial_record": {
                        "net_price": fin_rec.net_price if fin_rec else None,
                        "gross_price": fin_rec.gross_price if fin_rec else None,
                    } if fin_rec else None
                })

            # Dodajemy kompletny słownik kroku do listy steps_with_options
            steps_with_options.append(step_data)

        # Zwracamy odpowiedź dopiero po przetworzeniu wszystkich kroków
        return Response({
            "product": {
                "id": product.id,
                "name": product.name,
                "description": product.description,
            },
            "steps": steps_with_options,
            "product_has_dimension": product_has_dimension
        }, status=status.HTTP_200_OK)



class ProductConfigAPIView(APIView):
    """
    GET: Zwraca konfigurację (dimensions, steps, etc.) dla danego produktu (kluczujemy po product_id).
    PATCH: Aktualizuje config JSON w ProductTypeConfig (z buildera Angular).
    """
    permission_classes = [AllowAny]

    def get(self, request, product_id):
        # Spróbuj pobrać ConfiguratorProduct
        product = get_object_or_404(ConfiguratorProduct, id=product_id)

        # Znajdź wpis w ProductTypeConfig powiązany przez product
        product_type_config = get_object_or_404(ProductTypeConfig, product=product)

        # Zwróć zawartość JSON z pola "config"
        return Response(product_type_config.config, status=status.HTTP_200_OK)

    def patch(self, request, product_id):
        product = get_object_or_404(ConfiguratorProduct, id=product_id)
        product_type_config = get_object_or_404(ProductTypeConfig, product=product)

        new_config = request.data.get('config', {})
        if not isinstance(new_config, dict):
            return Response({"error": "config must be a JSON object."}, status=status.HTTP_400_BAD_REQUEST)

        # Zapisanie w bazie
        product_type_config.config = new_config
        product_type_config.save()

        return Response({"message": "Configuration updated successfully."}, status=status.HTTP_200_OK)


class ConfiguratorProductListAPIView(APIView):
    """
    Endpoint zwracający listę konfiguratorów produktów,
    filtrowaną po nazwie (query) i nazwie sklepu (store_name).
    """
    permission_classes = [AllowAny]

    def get(self, request):
        search_query = request.query_params.get('search', '').strip()
        store_query = request.query_params.get('store_name', '').strip()

        # Filtrowanie: sprawdzamy, czy nazwa produktu zawiera szukaną frazę
        # oraz czy powiązany store (jeśli istnieje) ma nazwę zawierającą store_query.
        qs = ConfiguratorProduct.objects.all()
        if search_query:
            qs = qs.filter(name__icontains=search_query)
        if store_query:
            qs = qs.filter(store__name__icontains=store_query)

        serializer = ConfiguratorProductSerializer(qs, many=True, context={'request': request})
        return Response(serializer.data)




class ValidatePriceAPIView(APIView):
    """
    POST  /api/configurator/validate-price/

    Body  {
      "productId":        12,
      "selectedOptions":  [{ "optionId": 101 }, { "optionId": 102 }],
      "dimensions":       { "x": 100, "y": 50, "z": 30 }   # cm
    }

    • Waliduje wymiary i opcje.
    • Zwraca:
        - area / volume,
        - cenę netto i brutto per-opcję,
        - sumaryczną cenę netto i brutto.
    """

    # ──────────────────────────────────────────────────────────
    #  POMOCNICZE
    # ──────────────────────────────────────────────────────────
    @staticmethod
    def _area_for_option(opt: ConfigurationOption,
                         x: Decimal, y: Decimal, z: Decimal) -> Decimal | None:
        """
        Zwraca powierzchnię (w m²) wymaganą przez daną opcję lub None,
        jeśli nie da się jej wyliczyć przy podanych wymiarach.
        """
        CM2_TO_M2 = Decimal("0.0001")

        # Wszystkie trzy wymiary → powierzchnia całkowita prostopadłościanu
        if opt.show_x and opt.show_y and opt.show_z and x and y and z:
            area_cm2 = 2 * (x * y + x * z + y * z)

        # Dwuwymiarowe ścianki
        elif opt.show_x and opt.show_y and x and y:          # XY
            area_cm2 = x * y
        elif opt.show_x and opt.show_z and x and z:          # XZ
            area_cm2 = x * z
        elif opt.show_y and opt.show_z and y and z:          # YZ
            area_cm2 = y * z
        else:
            return None

        return area_cm2 * CM2_TO_M2

    # ──────────────────────────────────────────────────────────
    #  GŁÓWNY handler POST
    # ──────────────────────────────────────────────────────────
    def post(self, request):
        product_id       = request.data.get("productId")
        selected_options = request.data.get("selectedOptions", [])
        dimensions       = request.data.get("dimensions", {})

        if not product_id or not selected_options or not dimensions:
            return Response(
                {"error": "Product ID, selected options and dimensions are required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # ── produkt ───────────────────────────────────────────
        product = get_object_or_404(ConfiguratorProduct, id=product_id)

        # ── wymiary (cm) ──────────────────────────────────────
        try:
            x = Decimal(str(dimensions.get("x", 0)))
            y = Decimal(str(dimensions.get("y", 0)))
            z = Decimal(str(dimensions.get("z", 0)))
        except (InvalidOperation, TypeError):
            return Response({"error": "Invalid dimensions format."},
                            status=status.HTTP_400_BAD_REQUEST)

        positive_dims = sum(d > 0 for d in (x, y, z))
        if positive_dims < 2:
            return Response(
                {"error": "At least two positive dimensions (x, y, z) are required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # ── powierzchnia / objętość globalna (info) ───────────
        cm2_to_m2 = Decimal("0.0001")
        computed_area_cm2 = x * y  # podstawowa ścianka XY
        if z > 0:
            computed_area_cm2 = 2 * (x*y + x*z + y*z)
            computed_volume   = (x * y * z) / Decimal("1000000")   # m³
        else:
            computed_volume = None
        computed_area = computed_area_cm2 * cm2_to_m2

        # ── pętla po opcjach ──────────────────────────────────
        total_net  = Decimal("0")
        total_gross = Decimal("0")
        computed_opts = []

        for opt_dict in selected_options:
            opt_id = opt_dict.get("optionId")
            if not opt_id:
                continue

            option = get_object_or_404(ConfigurationOption, id=opt_id)

            # ► powierzchnia zależna od flag
            area = self._area_for_option(option, x, y, z)
            if area is None:
                continue

            fin = option.financial_record
            if not fin or fin.net_price == 0:
                continue

            try:
                price_net   = Decimal(str(fin.net_price))
                price_gross = Decimal(str(fin.gross_price))
            except (InvalidOperation, TypeError):
                continue

            vat_rate = price_gross / price_net - Decimal("1")
            opt_net   = price_net * area
            opt_gross = opt_net  * (Decimal("1") + vat_rate)

            computed_opts.append({
                "optionId":         opt_id,
                "area":             float(area),
                "optionNetTotal":   float(opt_net),
                "optionGrossTotal": float(opt_gross),
            })

            total_net   += opt_net
            total_gross += opt_gross

        if total_net == 0:
            return Response(
                {"error": "Failed to calculate price based on selected options and dimensions."},
                status=status.HTTP_400_BAD_REQUEST
            )

        return Response(
            {
                "area":            float(computed_area),
                "volume":          float(computed_volume) if computed_volume else None,
                "totalNetPrice":   float(total_net),
                "totalGrossPrice": float(total_gross),
                "computedOptions": computed_opts,
            },
            status=status.HTTP_200_OK
        )