from django.urls import path

from .views import LogoutView, AuthView


urlpatterns = [
    path("logout/", LogoutView.as_view(), name="logout"),
    path("auth/", AuthView.as_view(), name="auth"),
]
    