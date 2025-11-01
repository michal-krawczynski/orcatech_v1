from django.contrib import admin
from .models import Portfolio, GalleryImage

class GalleryImageInline(admin.TabularInline):
    model = GalleryImage
    extra = 1  # Liczba dodatkowych pól obrazów do dodania

@admin.register(Portfolio)
class PortfolioAdmin(admin.ModelAdmin):
    list_display = ('title', 'created_at')
    search_fields = ('title', 'description')
    inlines = [GalleryImageInline]

@admin.register(GalleryImage)
class GalleryImageAdmin(admin.ModelAdmin):
    list_display = ('portfolio', 'caption', 'image')
