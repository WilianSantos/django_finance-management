from django.db import models
from django.contrib.auth.models import User

class UserFinanceSummary(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='finance_summary')
    total_income = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    total_expense = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    current_balance = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)

    def save(self, *args, **kwargs):
        self.current_balance = self.total_income - self.total_expense
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Resumo de Finanças do Usuário {self.user.username}"

