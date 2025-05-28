from django.contrib.auth.models import User
from rest_framework import serializers

from .models import UserFinanceSummary


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "password", "username", "first_name", "last_name", "email"]
        extra_kwargs = {"password": {"write_only": True}}

    def create(self, validated_data):
        user = User.objects.create_user(**validated_data)
        return user
    

class UserFinanceSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = UserFinanceSummary
        fields = '__all__'


class MessageSerializer(serializers.Serializer):
    detail = serializers.CharField(help_text="Mensagem de informação")


class CustomTokenResponseSerializer(serializers.Serializer):
    detail = serializers.CharField()
    user_id = serializers.IntegerField()
