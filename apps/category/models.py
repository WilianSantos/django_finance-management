from django.db import models
from django.contrib.auth.models import User


class Category(models.Model):
    CATEGORY_TYPES = [
        ('income', 'Income'),
        ('expense', 'Expense'),
        ('both', 'Both'),
    ]
    name = models.CharField(max_length=100, null=False, blank=False)
    type = models.CharField(max_length=10, choices=CATEGORY_TYPES, null=False, blank=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=False, blank=False)

    class Meta:
        ordering = ['user']
        unique_together = ('name', 'type')
