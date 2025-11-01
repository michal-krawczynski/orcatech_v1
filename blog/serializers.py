from rest_framework import serializers
from .models import Post, Comment, PostGallery, Category, Tag

class PostGallerySerializer(serializers.ModelSerializer):
    class Meta:
        model = PostGallery
        fields = ['id', 'image', 'caption']

class CommentSerializer(serializers.ModelSerializer):
    author = serializers.ReadOnlyField(source='author.username')

    class Meta:
        model = Comment
        fields = ['id', 'post', 'author', 'content', 'created_at']
        read_only_fields = ['post', 'author', 'created_at']

class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name', 'slug', 'description']

class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ['id', 'name', 'slug']

class PostSerializer(serializers.ModelSerializer):
    tags = serializers.ListField(
        child=serializers.CharField(), write_only=True
    )
    categories = serializers.ListField(
        child=serializers.CharField(), write_only=True
    )

    tags_details = TagSerializer(source='tags', many=True, read_only=True)
    categories_details = CategorySerializer(source='categories', many=True, read_only=True)

    author = serializers.ReadOnlyField(source='author.get_full_name')
    store = serializers.ReadOnlyField(source='store.slug')  # Dodane pole sklepu (slug)
    main_image = serializers.ImageField(required=False, allow_null=True)
    gallery = PostGallerySerializer(many=True, read_only=True)

    class Meta:
        model = Post
        fields = [
            'id',
            'title',
            'content',
            'tags',
            'categories',
            'tags_details',
            'categories_details',
            'author',
            'store',
            'main_image',
            'gallery',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['author', 'store', 'created_at', 'updated_at', 'gallery']

    def create(self, validated_data):
        tags = validated_data.pop('tags', [])
        categories = validated_data.pop('categories', [])
        store = self.context.get('store')  # Dodane: store przekazany w widoku
        user = self.context['request'].user

        post = Post.objects.create(author=user, store=store, **validated_data)

        for tag_name in tags:
            tag, _ = Tag.objects.get_or_create(name=tag_name)
            post.tags.add(tag)

        for category_name in categories:
            category, _ = Category.objects.get_or_create(name=category_name)
            post.categories.add(category)

        return post

    def update(self, instance, validated_data):
        tags = validated_data.pop('tags', None)
        categories = validated_data.pop('categories', None)

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        if tags is not None:
            instance.tags.clear()
            for tag_name in tags:
                tag, _ = Tag.objects.get_or_create(name=tag_name)
                instance.tags.add(tag)

        if categories is not None:
            instance.categories.clear()
            for category_name in categories:
                category, _ = Category.objects.get_or_create(name=category_name)
                instance.categories.add(category)

        return instance

    def to_representation(self, instance):
        rep = super().to_representation(instance)
        rep['tags'] = [tag.name for tag in instance.tags.all()]
        rep['categories'] = [cat.name for cat in instance.categories.all()]
        return rep
