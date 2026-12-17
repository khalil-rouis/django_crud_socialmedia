from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import LoginSerializer, RegisterSerializer, UserSerializer, tokens_for

AuthResponse = inline_serializer(
    name="AuthResponse",
    fields={
        "user": UserSerializer(),
        "tokens": inline_serializer(
            name="Tokens",
            fields={"refresh": serializers.CharField(), "access": serializers.CharField()},
        ),
    },
)


class RegisterView(APIView):
    """POST /api/auth/register/ — create an account and receive JWT tokens."""

    permission_classes = [AllowAny]
    authentication_classes = []
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @extend_schema(request=RegisterSerializer, responses={201: AuthResponse}, tags=["Auth"])
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        data = {
            "user": UserSerializer(user, context={"request": request}).data,
            "tokens": tokens_for(user),
        }
        return Response(data, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    """POST /api/auth/login/ — log in with email and password and receive JWT tokens."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=LoginSerializer, responses={200: AuthResponse}, tags=["Auth"])
    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        data = {
            "user": UserSerializer(user, context={"request": request}).data,
            "tokens": tokens_for(user),
        }
        return Response(data, status=status.HTTP_200_OK)
