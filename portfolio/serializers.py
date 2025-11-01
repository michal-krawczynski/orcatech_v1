# serializers.py

from rest_framework import serializers
from .models import Portfolio, GalleryImage
from django.contrib.auth import get_user_model

User = get_user_model()

class GalleryImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = GalleryImage
        fields = ['id', 'image', 'caption']

class PortfolioSerializer(serializers.ModelSerializer):
    images = GalleryImageSerializer(many=True, read_only=True)
    author = serializers.ReadOnlyField(source='author.get_full_name')  # Pobranie pełnego imienia i nazwiska autora

    main_image = serializers.ImageField(required=False, allow_null=True)

    class Meta:
        model = Portfolio
        fields = ['id', 'title', 'description', 'author', 'main_image', 'created_at', 'images']
        read_only_fields = ['author', 'created_at', 'images']
