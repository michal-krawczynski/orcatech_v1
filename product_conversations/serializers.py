from rest_framework import serializers
from .models import (
    ProductInquiryThread,
    ProductInquiryMessage,
    SellerChatThread,
    SellerChatMessage,
    SellerChatGroup,
    SellerGroupMessage
)


class MessageSerializer(serializers.ModelSerializer):
    author_is_seller = serializers.SerializerMethodField()

    class Meta:
        model = ProductInquiryMessage
        fields = (
            'id', 'author', 'author_is_seller',
            'body', 'attachment', 'created_at', 'is_read'
        )
        read_only_fields = ('id', 'author', 'author_is_seller', 'created_at', 'is_read')

    def get_author_is_seller(self, obj):
        return obj.author == obj.thread.product.store.owner


class ThreadSerializer(serializers.ModelSerializer):
    messages = MessageSerializer(many=True, read_only=True)
    message = serializers.CharField(write_only=True)
    product_name = serializers.CharField(source='product.name', read_only=True)
    buyer_full_name = serializers.SerializerMethodField()
    last_message_preview = serializers.SerializerMethodField()

    class Meta:
        model = ProductInquiryThread
        fields = (
            'id', 'product', 'buyer', 'seller', 'product_name', 'buyer_full_name', 'last_message_preview',
            'status', 'created_at', 'closed_at', 'messages', 'message'
        )
        read_only_fields = ('buyer', 'seller', 'status')

    def create(self, validated_data):
        message = validated_data.pop('message')
        product = validated_data.pop('product')
        buyer = self.context['request'].user
        seller = product.store

        thread = ProductInquiryThread.objects.create(
            product=product,
            buyer=buyer,
            seller=seller,
        )

        ProductInquiryMessage.objects.create(
            thread=thread,
            author=buyer,
            body=message
        )

        return thread

    def get_buyer_full_name(self, obj):
        return obj.buyer.get_full_name() or obj.buyer.email

    def get_last_message_preview(self, obj):
        last_msg = obj.messages.order_by('-created_at').first()
        return last_msg.body[:80] if last_msg else None


# ===== Sprzedawca -> sprzedawca

class SellerChatMessageSerializer(serializers.ModelSerializer):
    author_email = serializers.EmailField(source='author.email', read_only=True)

    class Meta:
        model = SellerChatMessage
        fields = ('id', 'thread', 'author', 'author_email', 'body', 'attachment', 'created_at', 'is_read')
        read_only_fields = ('id', 'author', 'author_email', 'created_at', 'is_read')


class SellerChatThreadSerializer(serializers.ModelSerializer):
    messages = SellerChatMessageSerializer(many=True, read_only=True)
    participants_emails = serializers.SerializerMethodField()

    class Meta:
        model = SellerChatThread
        fields = ('id', 'participants', 'participants_emails', 'messages', 'created_at', 'updated_at')

    def get_participants_emails(self, obj):
        return [u.email for u in obj.participants.all()]


# ===== Czat grupowy między sprzedawcami

class SellerGroupMessageSerializer(serializers.ModelSerializer):
    author_email = serializers.EmailField(source='author.email', read_only=True)

    class Meta:
        model = SellerGroupMessage
        fields = ('id', 'group', 'author', 'author_email', 'body', 'attachment', 'created_at', 'is_read_by')
        read_only_fields = ('id', 'author', 'author_email', 'created_at', 'is_read_by')


class SellerChatGroupSerializer(serializers.ModelSerializer):
    messages = SellerGroupMessageSerializer(many=True, read_only=True)
    members_emails = serializers.SerializerMethodField()

    class Meta:
        model = SellerChatGroup
        fields = ('id', 'name', 'created_by', 'members', 'members_emails', 'messages', 'created_at')
        read_only_fields = ('created_by',)

    def get_members_emails(self, obj):
        return [u.email for u in obj.members.all()]

    def create(self, validated_data):
        request = self.context['request']
        group = SellerChatGroup.objects.create(
            name=validated_data['name'],
            created_by=request.user
        )
        group.members.set(validated_data['members'] + [request.user])
        return group
