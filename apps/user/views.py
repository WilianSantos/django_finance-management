from django.contrib.auth.models import User
from django.core import signing
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import viewsets, permissions, status, filters
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken, AccessToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .serializers import UserSerializer, UserFinanceSummarySerializer, MessageSerializer, CustomTokenResponseSerializer
from .models import UserFinanceSummary
from .authentication import CustomJWTAuthentication


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer

    def get_permissions(self):
        if self.action == 'create':
            return [permissions.AllowAny()]
        return [permissions.IsAuthenticated()]
    
    def get_authenticators(self):
        if self.request.method == 'POST':
            return []  # Nenhum autenticador para rota pública
        return [CustomJWTAuthentication()]


class UserFinanceSummaryViewSet(viewsets.ModelViewSet):
    queryset = UserFinanceSummary.objects.all()
    serializer_class = UserFinanceSummarySerializer

    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,     
    ]
    
    filterset_fields = ["user"]


class CustomTokenObtainPairView(TokenObtainPairView):
    serializer_class = TokenObtainPairSerializer

    @swagger_auto_schema(
        operation_summary="Login com JWT e retorno via cookies",
        operation_description="Autentica o usuário, retorna `user_id` no corpo e define os tokens JWT criptografados em cookies.",
        responses={
            200: CustomTokenResponseSerializer
        }
    )
    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)

        if response.status_code == 200:
            # Criptografar os tokens
            encrypted_access = signing.dumps(response.data["access"])
            encrypted_refresh = signing.dumps(response.data["refresh"])

            # Extrair user_id do token
            access = AccessToken(response.data["access"])
            user_id = access.get("user_id")

            response.data = {
                "detail": "Login realizado com sucesso",
                "user_id": user_id
            }

            # Define cookie com o token de acesso criptografado
            response.set_cookie(
                key="access_token",
                value=encrypted_access,
                httponly=True,  
                secure=True,  
                samesite="None",  
                max_age=60 * 10,  # 10 minutos
                path="/",  
            )

            # Define cookie com o refresh token criptografado
            response.set_cookie(
                key="refresh_token",
                value=encrypted_refresh,
                httponly=True,  
                secure=True,  
                samesite="None",  
                max_age=60 * 60 * 24 * 5,  # 5 dias
                path="/",  
            )

            response["Access-Control-Allow-Credentials"] = "true"

        return response


class CustomTokenRefreshView(TokenRefreshView):
    def post(self, request, *args, **kwargs):
        encrypted_refresh_token = request.COOKIES.get("refresh_token")

        if encrypted_refresh_token is None:
            return Response({"detail": "Refresh token não encontrado"}, status=401)

        try:
            # Descriptografar o refresh token
            refresh_token = signing.loads(encrypted_refresh_token)

            # Validar o refresh token
            valid_refresh = RefreshToken(refresh_token)
            
            # Gerar novo access token e criptografar
            new_access_token = str(valid_refresh.access_token)
            encrypted_access = signing.dumps(new_access_token)

            response = Response({"message": "Token renovado"})
            response.set_cookie(
                key="access_token",
                value=encrypted_access,
                httponly=True,
                secure=True,
                samesite="None",
                max_age=60 * 10,  # 10 min
                path="/", 
            )
            return response

        except signing.BadSignature:
            return Response(
                {"detail": "Refresh token inválido ou corrompido"}, status=401
            )
        except Exception as e:
            return Response(
                {"detail": "Refresh token inválido ou expirado"}, status=401
            )


class LogoutView(APIView):
    @swagger_auto_schema(
        operation_description="Rota para realizar logout do usuário removendo os cookies de autenticação.",
        responses={
            205: openapi.Response(
                description="Remoção dos cookies concluída", schema=MessageSerializer
            )
        },
    )
    def post(self, request):
        response = Response(
            {"detail": "Logout realizado com sucesso"},
            status=status.HTTP_205_RESET_CONTENT,
        )

        response.delete_cookie("access_token", path="/")
        response.delete_cookie("refresh_token", path="/")

        return response
    

class AuthView(APIView):
    @swagger_auto_schema(
        operation_description="Rota para verificar se o usuário esta logado.",
        responses={
            200: openapi.Response(
                description="Remoção dos cookies concluída", schema=MessageSerializer
            )
        },
    )
    def post(self, request):
        return Response(
            {"detail": "Autenticado"},
            status=status.HTTP_200_OK,
        )
