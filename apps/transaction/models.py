from django.db import models
from django.contrib.auth.models import User

from apps.category.models import Category
from apps.debt.models import Debt, DebtInstallment
from apps.user.models import UserFinanceSummary


class Transaction(models.Model):
    TRANSACTION_TYPES = [
        ('income', 'Income'),
        ('expense', 'Expense'),
    ]
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    type = models.CharField(max_length=10, choices=TRANSACTION_TYPES)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    description = models.CharField(max_length=255)
    date = models.DateField()
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True)
    notes = models.TextField(blank=True, null=True)
    debt = models.ForeignKey(Debt, on_delete=models.CASCADE, null=True, blank=True)
    installment = models.ForeignKey(DebtInstallment, on_delete=models.CASCADE, null=True, blank=True)

    def save(self, *args, **kwargs):
        user_summary, _ = UserFinanceSummary.objects.get_or_create(user=self.user)
        
        # Se é uma nova transação (não tem pk)
        if not self.pk:
            if self.type == 'expense':
                user_summary.total_expense += self.amount
            elif self.type == 'income':
                user_summary.total_income += self.amount
        else:
            old_transaction = Transaction.objects.get(pk=self.pk)
            
            if old_transaction.type == 'expense':
                user_summary.total_expense -= old_transaction.amount
            elif old_transaction.type == 'income':
                user_summary.total_income -= old_transaction.amount
            
            if self.type == 'expense':
                user_summary.total_expense += self.amount
            elif self.type == 'income':
                user_summary.total_income += self.amount
        
        user_summary.save()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        user_summary, _ = UserFinanceSummary.objects.get_or_create(user=self.user)
        
        if self.type == 'expense':
            user_summary.total_expense -= self.amount
        elif self.type == 'income':
            user_summary.total_income -= self.amount
        
        user_summary.save()
        super().delete(*args, **kwargs)

    class Meta:
        ordering = ['user']