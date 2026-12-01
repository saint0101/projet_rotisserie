"""API REST des comptes : utilisateur courant, liste des utilisateurs (gérant)."""

from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import User
from .permissions import HasRolePermission
from .serializers import MeSerializer, UserSerializer


class MeView(APIView):
    """GET /api/v1/accounts/me/ : profil et droits effectifs de l'utilisateur connecté."""

    permission_classes = [IsAuthenticated]
    serializer_class = MeSerializer  # documentation OpenAPI

    @extend_schema(responses=MeSerializer)
    def get(self, request: Request) -> Response:
        return Response(MeSerializer(request.user).data)


class UserViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/v1/accounts/users/ : comptes (réservé au gérant, 2FA validée)."""

    queryset = User.objects.exclude(role="").order_by("role", "first_name")
    serializer_class = UserSerializer
    permission_classes = [HasRolePermission]
    required_permission = "users.manage"
