from django.contrib import admin
from .models import Category, Thread, Post

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'description')
    search_fields = ('name', 'description')


class PostInline(admin.TabularInline):
    model = Post
    extra = 1
    fields = ('author', 'content', 'created_at')
    readonly_fields = ('created_at',)
    show_change_link = True


@admin.register(Thread)
class ThreadAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'author', 'created_at', 'updated_at')
    list_filter = ('category', 'author')
    search_fields = ('title',)
    inlines = [PostInline]


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ('id', 'thread', 'author', 'created_at')
    list_filter = ('thread', 'author')
    search_fields = ('content',)
