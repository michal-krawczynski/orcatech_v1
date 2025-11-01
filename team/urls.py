from django.urls import path
from .views import TeamMemberListView, StoreTeamMemberListView, StoreTeamMemberDetailView, \
    StoreTeamMemberListCreateAPIView, StoreTeamMemberDetailAPIView

urlpatterns = [
    path('', TeamMemberListView.as_view(), name='team'),
    path('store/<str:slug>/team/', StoreTeamMemberListView.as_view(), name='store-team-members'),
    path('store/<str:store_slug>/team/<int:pk>/', StoreTeamMemberDetailView.as_view(),
         name='store-team-member-detail'),
    path('my-store/members/', StoreTeamMemberListCreateAPIView.as_view(), name='team-member-list-create'),
    path('my-store/members/<int:pk>/', StoreTeamMemberDetailAPIView.as_view(), name='team-member-detail'),
]
