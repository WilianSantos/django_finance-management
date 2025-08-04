from django.core import signing
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin
from django.conf import settings
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.tokens import RefreshToken, TokenError


class RefreshTokenMiddleware(MiddlewareMixin):
    def process_response(self, request, response):
        # Só tenta renovar se for 401 e tiver refresh token
        if response.status_code == 401 and request.COOKIES.get("refresh_token"):
            encrypted_refresh_token = request.COOKIES.get("refresh_token")

            try:
                fernet = settings.FERNET
                # Descriptografar o refresh token
                refresh_token = fernet.decrypt(encrypted_refresh_token.encode()).decode()
                
                # Criar novo access token
                refresh = RefreshToken(refresh_token)
                new_access_token = str(refresh.access_token)
                
                # Criptografar o novo access token
                encrypted_access = fernet.encrypt(new_access_token.encode()).decode()

                # Criar nova resposta com token renovado
                new_response = JsonResponse({"detail": "Token renovado"})
                
                # Copiar cabeçalhos CORS da resposta original
                cors_headers = [
                    "Access-Control-Allow-Origin",
                    "Access-Control-Allow-Methods", 
                    "Access-Control-Allow-Headers",
                    "Access-Control-Allow-Credentials",
                    "Access-Control-Expose-Headers",
                    "Access-Control-Max-Age",
                ]
                
                for header in cors_headers:
                    if header in response:
                        new_response[header] = response[header]

                # Configurar CORS para Vercel
                origin = request.headers.get("Origin")
                if origin and "vercel" in origin:
                    new_response["Access-Control-Allow-Origin"] = origin
                    new_response["Access-Control-Allow-Credentials"] = "true"

                # Definir novo cookie com access token criptografado
                new_response.set_cookie(
                    key="access_token",
                    value=encrypted_access,
                    httponly=True,
                    secure=True,
                    samesite="None",
                    max_age=60 * 10,  # 10 minutos
                )

                return new_response

            except (TokenError, InvalidToken, signing.BadSignature):
                # Refresh inválido ou corrompido -> forçar logout
                new_response = JsonResponse(
                    {"detail": "Sessão expirada. Faça login novamente."}, 
                    status=401
                )
                
                # Copiar cabeçalhos CORS
                for header in cors_headers:
                    if header in response:
                        new_response[header] = response[header]

                # Configurar CORS para Vercel
                origin = request.headers.get("Origin")
                if origin and "vercel" in origin:
                    new_response["Access-Control-Allow-Origin"] = origin
                    new_response["Access-Control-Allow-Credentials"] = "true"

                # Remover cookies
                new_response.delete_cookie("access_token", path="/", samesite="None")
                new_response.delete_cookie("refresh_token", path="/", samesite="None")
                
                return new_response

        return response