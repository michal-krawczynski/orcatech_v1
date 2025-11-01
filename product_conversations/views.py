from django.core.exceptions import ValidationError
from django.db.models import Q
from rest_framework import generics, permissions, status
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ProductInquiryMessage, SellerChatThread, SellerChatMessage, SellerChatGroup
from product_conversations.models import ProductInquiryThread
from product_conversations.serializers import ThreadSerializer, MessageSerializer, SellerChatThreadSerializer, \
    SellerChatMessageSerializer, SellerChatGroupSerializer
from products.models import Product


class ThreadListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        threads = ProductInquiryThread.objects.filter(
            Q(buyer=user) | Q(seller__owner=user)
        )
        serializer = ThreadSerializer(threads, many=True)
        return Response(serializer.data)

    def post(self, request):
        product_id = request.data.get('product')
        message = request.data.get('message')
        product = get_object_or_404(Product, id=product_id)
        buyer = request.user
        seller = product.store

        # 👉 SPRAWDŹ czy taki wątek już istnieje:
        existing = ProductInquiryThread.objects.filter(
            product=product,
            buyer=buyer
        ).first()

        if existing:
            # zwróć już istniejący wątek
            serializer = ThreadSerializer(existing)
            return Response(serializer.data, status=status.HTTP_200_OK)

        # 🆕 Jeśli nie ma → utwórz nowy
        thread = ProductInquiryThread.objects.create(
            product=product,
            buyer=buyer,
            seller=seller
        )

        if message:
            ProductInquiryMessage.objects.create(
                thread=thread,
                author=buyer,
                body=message
            )

        serializer = ThreadSerializer(thread)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class MessageCreateView(generics.CreateAPIView):
    serializer_class = MessageSerializer
    permission_classes = [permissions.IsAuthenticated]

    def perform_create(self, serializer):
        thread = get_object_or_404(
            ProductInquiryThread,
            id=self.kwargs['thread_id']
        )

        if thread.status == ProductInquiryThread.Status.CLOSED:
            raise ValidationError('Wątek zamknięty.')

        # to wystarczy
        serializer.save(author=self.request.user, thread=thread)




class MessageListView(generics.ListAPIView):
    serializer_class = MessageSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        thread_id = self.kwargs['thread_id']
        thread = get_object_or_404(ProductInquiryThread, id=thread_id)

        user = self.request.user
        if thread.buyer != user and thread.seller.owner != user:
            raise ValidationError('Brak dostępu do tej rozmowy.')

        return thread.messages.all()


class ThreadDetailView(generics.RetrieveAPIView):
    queryset = ProductInquiryThread.objects.all()
    serializer_class = ThreadSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        return ProductInquiryThread.objects.filter(
            Q(buyer=user) | Q(seller__owner=user)
        )


class SellerThreadListView(generics.ListAPIView):
    serializer_class = ThreadSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return ProductInquiryThread.objects.filter(
            seller__owner=self.request.user
        ).order_by('-created_at')


class SellerChatThreadListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        threads = SellerChatThread.objects.filter(participants=request.user)
        serializer = SellerChatThreadSerializer(threads, many=True)
        return Response(serializer.data)

    def post(self, request):
        participants = request.data.get("participants")
        if not participants or request.user.id not in participants:
            return Response({"detail": "Musisz być uczestnikiem rozmowy."}, status=400)

        thread = SellerChatThread.objects.create()
        thread.participants.set(participants)
        serializer = SellerChatThreadSerializer(thread)
        return Response(serializer.data, status=201)


class SellerChatMessageListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, thread_id):
        thread = get_object_or_404(SellerChatThread, id=thread_id)
        if request.user not in thread.participants.all():
            raise ValidationError("Brak dostępu do tej rozmowy")

        messages = thread.messages.all()
        serializer = SellerChatMessageSerializer(messages, many=True)
        return Response(serializer.data)

    def post(self, request, thread_id):
        thread = get_object_or_404(SellerChatThread, id=thread_id)
        if request.user not in thread.participants.all():
            raise ValidationError("Nie jesteś uczestnikiem tej rozmowy")

        body = request.data.get("body")
        if not body:
            return Response({"detail": "Treść wiadomości jest wymagana"}, status=400)

        msg = SellerChatMessage.objects.create(
            thread=thread,
            author=request.user,
            body=body
        )
        serializer = SellerChatMessageSerializer(msg)
        return Response(serializer.data, status=201)


class SellerChatGroupListCreateView(generics.ListCreateAPIView):
    serializer_class = SellerChatGroupSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return SellerChatGroup.objects.filter(members=self.request.user)

    def perform_create(self, serializer):
        group = serializer.save()
        group.members.add(self.request.user)


class SellerChatGroupDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = SellerChatGroupSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return SellerChatGroup.objects.filter(members=self.request.user)