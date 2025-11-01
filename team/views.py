from rest_framework import generics
from rest_framework.exceptions import PermissionDenied
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated, AllowAny

from stores.models import Store
from .models import TeamMember
from .serializers import TeamMemberSerializer


class TeamMemberListView(generics.ListAPIView):
    queryset = TeamMember.objects.all()
    serializer_class = TeamMemberSerializer


class StoreTeamMemberListView(generics.ListAPIView):
    serializer_class = TeamMemberSerializer
    permission_classes = [AllowAny]
    def get_queryset(self):
        slug = self.kwargs.get("slug")
        store = get_object_or_404(Store, slug=slug)
        return TeamMember.objects.filter(store=store)


class StoreTeamMemberDetailView(generics.RetrieveAPIView):
    serializer_class = TeamMemberSerializer
    permission_classes = [AllowAny]
    def get_object(self):
        store_slug = self.kwargs.get('store_slug')
        pk = self.kwargs.get('pk')  # <- id członka zespołu
        return get_object_or_404(TeamMember, store__slug=store_slug, pk=pk)


class StoreTeamMemberListCreateAPIView(generics.ListCreateAPIView):
    """
    GET  /team/my-store/members/      — listuje wszystkich członków zespołu sklepu właściciela
    POST /team/my-store/members/      — dodaje nowego członka (automatycznie przypisuje store)
    """
    serializer_class = TeamMemberSerializer
    permission_classes = [IsAuthenticated]

    def get_store(self):
        store = getattr(self.request.user, 'store', None)
        if not store:
            raise PermissionDenied("Nie masz przypisanego sklepu.")
        return store

    def get_queryset(self):
        return TeamMember.objects.filter(store=self.get_store())

    def perform_create(self, serializer):
        serializer.save(store=self.get_store())


class StoreTeamMemberDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /team/my-store/members/{pk}/  — szczegóły członka
    PATCH  /team/my-store/members/{pk}/  — edycja
    DELETE /team/my-store/members/{pk}/  — usuwanie
    """
    serializer_class = TeamMemberSerializer

    def get_store(self):
        store = getattr(self.request.user, 'store', None)
        if not store:
            raise PermissionDenied("Nie masz przypisanego sklepu.")
        return store

    def get_queryset(self):
        return TeamMember.objects.filter(store=self.get_store())
