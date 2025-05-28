from django.core import signing
from rest_framework.exceptions import AuthenticationFailed, NotAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication


class CustomJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        encrypted_token = request.COOKIES.get("access_token")

        if encrypted_token is None:
            raise NotAuthenticated(detail="Token não encontrado no cookie")

        try:
            # Descriptografar o token
            raw_token = signing.loads(encrypted_token)
            
            # Validar o token JWT
            validated_token = self.get_validated_token(raw_token)
            
            # Retornar usuário e token validado
            return self.get_user(validated_token), validated_token
            
        except signing.BadSignature:
            raise AuthenticationFailed(detail="Token corrompido")
        except Exception:
            raise AuthenticationFailed(detail="Token inválido ou expirado")