from decimal import Decimal

from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.db.models import Avg
from math import ceil
from oauth2_provider.contrib.rest_framework import OAuth2Authentication
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAdminUser, AllowAny
from rest_framework import status

from configurator_financial.models import FinancialRecord, ProductFinancial
from configurator_products.models import ConfiguratorProduct, ConfigurationOption
from configurator_financial.serializers import FinancialRecordSerializer, ProductFinancialSerializer

class FinancialOverviewAPIView(APIView):
    """
    API to fetch all configurator_products and group FinancialRecords by product.
    """
    permission_classes = [IsAdminUser]
    authentication_classes = [OAuth2Authentication]

    def get(self, request):
        products = ConfiguratorProduct.objects.all()
        data = []

        for product in products:
            # Fetch all configurator_financial records related to the product
            financial_records = FinancialRecord.objects.filter(
                component_type=ContentType.objects.get_for_model(ConfigurationOption),
                component_id__in=ConfigurationOption.objects.filter(step__product=product).values_list('id', flat=True)
            )

            # Calculate average margin
            average_margin = financial_records.aggregate(avg_margin=models.Avg('margin'))['avg_margin'] or 0

            # Serialize configurator_financial records
            serialized_records = FinancialRecordSerializer(financial_records, many=True).data

            # Add product configurator_financial overview to the response
            data.append({
                "product_id": product.id,
                "product_name": product.name,
                "average_margin": round(average_margin, 2),
                "financial_records": serialized_records,
            })

        return Response(data, status=status.HTTP_200_OK)


class UpdateFinancialRecordAPIView(APIView):
    """
    API to update FinancialRecord fields (cost, margin) and return updated prices.
    """
    permission_classes = [IsAdminUser]
    authentication_classes = [OAuth2Authentication]

    def patch(self, request, record_id):
        try:
            financial_record = FinancialRecord.objects.get(id=record_id)
        except FinancialRecord.DoesNotExist:
            return Response({"error": "FinancialRecord not found."}, status=status.HTTP_404_NOT_FOUND)

        cost = request.data.get('cost')
        margin = request.data.get('margin')

        if cost is not None:
            financial_record.cost = cost
        if margin is not None:
            financial_record.margin = margin

        financial_record.save()
        return Response({
            "id": financial_record.id,
            "net_price": financial_record.net_price,
            "gross_price": financial_record.gross_price,
        }, status=status.HTTP_200_OK)

class UpdateGlobalMarginAPIView(APIView):
    """
    API to update global margin for all configurator_financial records of a product.
    """
    permission_classes = [IsAdminUser]
    authentication_classes = [OAuth2Authentication]

    def patch(self, request, product_id):
        margin = request.data.get('margin')

        if margin is None:
            return Response({"error": "Margin is required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            product = ConfiguratorProduct.objects.get(id=product_id)
        except ConfiguratorProduct.DoesNotExist:
            return Response({"error": "Product not found."}, status=status.HTTP_404_NOT_FOUND)

        records = FinancialRecord.objects.filter(productfinancial__product=product)
        records.update(margin=margin)

        return Response({
            "message": "Global margin updated successfully.",
            "average_margin": records.aggregate(avg_margin=models.Avg('margin'))['avg_margin']
        }, status=status.HTTP_200_OK)


class FinancialProductDetailAPIView(APIView):
    """
    API to fetch and manage configurator_financial details of a specific product.
    """
    permission_classes = [IsAdminUser]
    authentication_classes = [OAuth2Authentication]

    def get(self, request, product_id):
        """
        Retrieve configurator_financial records and the average margin for the specified product.
        """
        try:
            product = ConfiguratorProduct.objects.get(id=product_id)
        except ConfiguratorProduct.DoesNotExist:
            return Response({"error": "Product not found."}, status=status.HTTP_404_NOT_FOUND)

        # Filter configurator_financial records related to the product
        financial_records = FinancialRecord.objects.filter(
            component_id__in=ConfigurationOption.objects.filter(step__product=product).values_list('id', flat=True),
            component_type=ContentType.objects.get_for_model(ConfigurationOption)
        )

        if not financial_records.exists():
            return Response({
                "product_id": product.id,
                "product_name": product.name,
                "average_margin": 0,
                "financial_records": []
            }, status=status.HTTP_200_OK)

        # Calculate the average margin
        average_margin = financial_records.aggregate(avg_margin=Avg('margin'))['avg_margin'] or 0

        # Serialize configurator_financial records
        serialized_records = FinancialRecordSerializer(financial_records, many=True).data

        return Response({
            "product_id": product.id,
            "product_name": product.name,
            "average_margin": round(average_margin, 2),
            "financial_records": serialized_records
        }, status=status.HTTP_200_OK)

class ValidateNetGrossPriceAPIView(APIView):
    """
    API to validate and calculate updated net and gross prices based on selected options and dimensions.
    """
    permission_classes = [AllowAny]

    def post(self, request, product_id):
        try:
            product = ConfiguratorProduct.objects.get(id=product_id)
        except ConfiguratorProduct.DoesNotExist:
            return Response({"error": "Product not found."}, status=status.HTTP_404_NOT_FOUND)

        selected_options = request.data.get("selected_options", [])  # List of selected option IDs
        dimensions = request.data.get("dimensions", {})  # Dimensions: x, y, z
        cost_per_square_meter = request.data.get("cost_per_square_meter", 100)  # Default cost per square meter

        total_net_price = Decimal(0)
        total_gross_price = Decimal(0)

        # Sum prices for selected options
        if selected_options:
            financial_records = FinancialRecord.objects.filter(
                component_type=ContentType.objects.get_for_model(ConfigurationOption),
                component_id__in=selected_options
            )
            for record in financial_records:
                total_net_price += record.net_price
                total_gross_price += record.gross_price

        # Calculate additional price for dimensions (if provided)
        width = Decimal(dimensions.get("x", 0))
        length = Decimal(dimensions.get("y", 0))
        if width > 0 and length > 0:
            area = ceil(width * length)  # Calculate area and round up
            dimension_net_price = area * Decimal(cost_per_square_meter)
            dimension_gross_price = dimension_net_price * Decimal(1.23)  # VAT 23%

            total_net_price += dimension_net_price
            total_gross_price += dimension_gross_price

        return Response({
            "total_net_price": round(total_net_price, 2),
            "total_gross_price": round(total_gross_price, 2),
        }, status=status.HTTP_200_OK)
