from django.contrib import admin
from django.urls import path, include
from rest_framework import routers, permissions

from drf_yasg import openapi
from drf_yasg.views import get_schema_view

from apps.user.views import UserViewSet, UserFinanceSummaryViewSet, CustomTokenObtainPairView, CustomTokenRefreshView
from apps.category.views import CategoryViewSet
from apps.debt.views import DebtViewSet, DebtInstallmentViewSet
from apps.transaction.views import TransactionViewSet


router = routers.DefaultRouter()

# User
router.register("api/finance/user", UserViewSet, basename="Usuário")
router.register("api/finance/user-summary", UserFinanceSummaryViewSet, basename="Sumario")

# Category
router.register("api/finance/category", CategoryViewSet, basename="Categoria")

# Debt
router.register("api/finance/debt", DebtViewSet, basename="Divida")
router.register("api/finance/debt-installment", DebtInstallmentViewSet, basename="Divida parcelada")

# Transaction
router.register("api/finance/transaction", TransactionViewSet, basename="Transações")


# Documentação
schema_view = get_schema_view(
    openapi.Info(
        title="API de Gestão de Finanças",
        default_version="v1",
        description="Gerenciador de dividas",
        contact=openapi.Contact(email="wilian.santos.dev@outlook.com"),
        license=openapi.License(name="BSD License"),
    ),
    public=True,
    permission_classes=[permissions.AllowAny],
    authentication_classes=[],
)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include(router.urls)),
    path('api/finance/', include('apps.user.urls')),
    
    path('api/token/', CustomTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', CustomTokenRefreshView.as_view(), name='token_refresh'),

    path('swagger<format>/', schema_view.without_ui(cache_timeout=0), name='schema-json'),
    path('swagger/', schema_view.with_ui('swagger', cache_timeout=0), name='schema-swagger-ui'),
    path('redoc/', schema_view.with_ui('redoc', cache_timeout=0), name='schema-redoc'),
]
