from django.contrib.auth.models import User
from django.conf import settings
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

    def get_queryset(self):
        """
        Override get_queryset para otimizações de query se necessário
        """
        # Só retorna transações do usuário autenticado
        return UserFinanceSummary.objects.filter(user=self.request.user).select_related(
            'user'
        )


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

            fernet = settings.FERNET
            access_encrypted = fernet.encrypt(response.data["access"].encode()).decode()
            refresh_encrypted = fernet.encrypt(response.data["refresh"].encode()).decode()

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
                value=access_encrypted,
                httponly=True,  
                secure=True,  
                samesite="None",  
                max_age=60 * 10,  # 10 minutos
                path="/",  
            )

            # Define cookie com o refresh token criptografado
            response.set_cookie(
                key="refresh_token",
                value=refresh_encrypted,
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
            fernet = settings.FERNET
            # Descriptografar o refresh token
            refresh_token = fernet.decrypt(encrypted_refresh_token.encode()).decode()

            # Validar o refresh token
            valid_refresh = RefreshToken(refresh_token)
            
            new_access_token = str(valid_refresh.access_token)
            encrypted_access = fernet.encrypt(new_access_token.encode()).decode()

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
