from rest_framework import serializers
from .models import Category, Thread, Post


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name', 'description']


class ThreadSerializer(serializers.ModelSerializer):
    author = serializers.SerializerMethodField()

    class Meta:
        model = Thread
        fields = ['id', 'category', 'author', 'title', 'created_at', 'updated_at']

    def get_author(self, obj):
        return obj.author.get_full_name()


class PostSerializer(serializers.ModelSerializer):
    author = serializers.SerializerMethodField()
    replies = serializers.SerializerMethodField()

    class Meta:
        model = Post
        fields = ['id', 'thread', 'author', 'content', 'created_at', 'parent', 'replies']

    def get_author(self, obj):
        return obj.author.get_full_name()

    def get_replies(self, obj):
        qs = obj.forum_replies.all()
        return PostSerializer(qs, many=True).data


class ThreadDetailSerializer(serializers.ModelSerializer):
    author = serializers.SerializerMethodField()
    posts = PostSerializer(source='forum_posts', many=True, read_only=True)

    class Meta:
        model = Thread
        fields = ['id', 'category', 'author', 'title', 'created_at', 'updated_at', 'posts']

    def get_author(self, obj):
        return obj.author.get_full_name()
