from django.urls import path
from . import views
from .views import (
    ThreadListCreateView,
    ThreadDetailView,
    SellerThreadListView,
    MessageCreateView,
    MessageListView,
    SellerChatThreadListCreateView,
    SellerChatMessageListCreateView,
    SellerChatGroupListCreateView,
    SellerChatGroupDetailView,
)

urlpatterns = [
    # 🔷 Kupujący ↔ Sprzedający
    path('threads/', ThreadListCreateView.as_view(), name='thread-list-create'),
    path('threads/<int:pk>/', ThreadDetailView.as_view(), name='thread-detail'),
    path('threads/<int:thread_id>/messages/', MessageListView.as_view(), name='message-list'),
    path('threads/<int:thread_id>/messages/send/', MessageCreateView.as_view(), name='message-create'),
    path('threads/seller/', SellerThreadListView.as_view(), name='seller-thread-list'),

    # 🔷 Sprzedający ↔ Sprzedający
    path('seller-chats/', SellerChatThreadListCreateView.as_view(), name='seller-chat-list-create'),
    path('seller-chats/<int:thread_id>/messages/', SellerChatMessageListCreateView.as_view(), name='seller-chat-messages'),

    # 🔷 Grupy sprzedawców
    path('seller-groups/', SellerChatGroupListCreateView.as_view(), name='seller-group-list-create'),
    path('seller-groups/<int:pk>/', SellerChatGroupDetailView.as_view(), name='seller-group-detail'),
]
