from django.db import models
from django.contrib.auth.models import User


class Debt(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    description = models.CharField(max_length=255)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    installment_count = models.IntegerField()
    start_date = models.DateField()
    paid_off = models.BooleanField(default=False)

    def __str__(self):
        return self.description
    
    class Meta:
        ordering = ['user']

class DebtInstallment(models.Model):
    debt = models.ForeignKey(Debt, on_delete=models.CASCADE, related_name='installments')
    installment_number = models.IntegerField()
    installment_amount = models.DecimalField(max_digits=12, decimal_places=2)
    due_date = models.DateField()
    paid = models.BooleanField(default=False)

    def __str__(self):
        return f"Parcelamento em {self.installment_number} de {self.debt.description}"
    
    class Meta:
        ordering = ['debt__user']
