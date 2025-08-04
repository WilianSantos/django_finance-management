from datetime import date
from dateutil.relativedelta import relativedelta

from django.forms import ValidationError
from rest_framework import viewsets, filters, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.decorators import action
from django_filters.rest_framework import DjangoFilterBackend
from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

from apps.user.models import UserFinanceSummary
from apps.category.models import Category
from .models import Transaction
from .serializers import TransactionSerializer


class TransactionViewSet(viewsets.ModelViewSet):
    queryset = Transaction.objects.all()
    serializer_class = TransactionSerializer

    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    
    ordering_fields = ["date"]
    filterset_fields = ["type", "category__name", "date"]
    search_fields = ["type", "category__name", "date"]

    @swagger_auto_schema(
        operation_summary="Resumo financeiro mensal por categoria",
        operation_description="Retorna o total de receitas e despesas do mês atual agrupadas por categoria para o usuário autenticado.",
        responses={
            200: openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    "balance": openapi.Schema(
                        type=openapi.TYPE_ARRAY,
                        items=openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "name": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    description="Nome da categoria"
                                ),
                                "income": openapi.Schema(
                                    type=openapi.TYPE_NUMBER,
                                    description="Total de receitas da categoria no mês atual"
                                ),
                                "expense": openapi.Schema(
                                    type=openapi.TYPE_NUMBER,
                                    description="Total de despesas da categoria no mês atual"
                                ),
                            }
                        )
                    )
                }
            )
        }
    )
    @action(detail=False, methods=["get"], url_path="monthly-balance-category")
    def get_monthly_balance_category(self, request):
        today = date.today()
        transactions = Transaction.objects.filter(user=request.user)
        categories = Category.objects.filter(user=request.user)

        
        data = []
        for category in categories:
            income = sum(
                t.amount for t in transactions
                if t.date.year == today.year and
                t.date.month == today.month and
                t.type == 'income' and
                t.category and t.category.id == category.id
            )
            expense = sum(
                t.amount for t in transactions
                if t.date.year == today.year and
                t.date.month == today.month and
                t.type == 'expense' and
                t.category and t.category.id == category.id
            )
            data.append({
                "name": category.name,
                "income": float(income),
                "expense": float(expense)
            })

        return Response({"balance": data}, status=status.HTTP_200_OK)
    
    @swagger_auto_schema(
        operation_summary="Resumo financeiro do mês atual",
        operation_description="Retorna as transações do tipo receita e despesa do mês atual para o usuário autenticado.",
        responses={
            200: openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'income': openapi.Schema(
                        type=openapi.TYPE_NUMBER
                    ),
                    'expense': openapi.Schema(
                        type=openapi.TYPE_NUMBER
                    ),
                }
            )
        }
    )
    @action(detail=False, methods=["get"], url_path="monthly-balance")
    def get_monthly_balance(self, request):
        today = date.today()

        transactions = Transaction.objects.filter(user=request.user)

        income = sum(
            transaction.amount for transaction in transactions
            if transaction.date.year == today.year
            and transaction.date.month == today.month
            and transaction.type == 'income'
        )
        

        expense = sum(
            transaction.amount for transaction in transactions
            if transaction.date.year == today.year
            and transaction.date.month == today.month
            and transaction.type == 'expense'
        )

        return Response({"income": float(income), "expense": float(expense)}, status=status.HTTP_200_OK)
    
    @swagger_auto_schema(
        operation_summary="Resumo financeiro dos últimos 6 meses",
        operation_description="Retorna o total de receitas e despesas de cada um dos últimos 6 meses para o usuário autenticado.",
        responses={
            200: openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    "balance": openapi.Schema(
                        type=openapi.TYPE_ARRAY,
                        items=openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "name": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    description="Mês/Ano no formato 'Mai/2025'"
                                ),
                                "income": openapi.Schema(
                                    type=openapi.TYPE_NUMBER,
                                    description="Total de receitas do mês"
                                ),
                                "expense": openapi.Schema(
                                    type=openapi.TYPE_NUMBER,
                                    description="Total de despesas do mês"
                                ),
                            },
                        ),
                    )
                }
            )
        }
    )
    @action(detail=False, methods=["get"], url_path="six-month-balance")
    def get_six_month_balance(self, request):
        today = date.today()

        transactions = Transaction.objects.filter(user=request.user)
        data = []

        for i in range(6, 0, -1):
            date_month = today - relativedelta(months=i)

            monthly_transactions = transactions.filter(
                date__year=date_month.year,
                date__month=date_month.month
            )

            expense = sum(t.amount for t in monthly_transactions if t.type == 'expense')
            income = sum(t.amount for t in monthly_transactions if t.type == 'income')

            data.append({
                "name": date_month.strftime("%b/%Y"),
                "expense": float(expense),
                "income": float(income)
            })

        return Response({"balance": data}, status=status.HTTP_200_OK)


    def update(self, request, *args, **kwargs):
        """
        Override update para garantir que mudanças via API também atualizem o resumo corretamente.
        Mesmo que o model já trate isso, é uma camada extra de segurança para bulk updates.
        """
        instance = self.get_object()

        if instance.user != request.user:
            raise PermissionDenied("Você não tem permissão para atualizar esta transação.")
        
        old_amount = instance.amount
        old_type = instance.type
        old_user = instance.user

        response = super().update(request, *args, **kwargs)
        instance.refresh_from_db()

        if instance.user != request.user:
            raise PermissionDenied("Você não tem permissão para atualizar esta transação.")

        # Se mudou de usuário, precisa ajustar os resumos de ambos
        if old_user != instance.user:
            # Remove do resumo do usuário antigo
            old_user_summary, _ = UserFinanceSummary.objects.get_or_create(user=old_user)
            if old_type == 'expense':
                old_user_summary.total_expense -= old_amount
            elif old_type == 'income':
                old_user_summary.total_income -= old_amount
            old_user_summary.save()

            # Adiciona ao resumo do novo usuário
            new_user_summary, _ = UserFinanceSummary.objects.get_or_create(user=instance.user)
            if instance.type == 'expense':
                new_user_summary.total_expense += instance.amount
            elif instance.type == 'income':
                new_user_summary.total_income += instance.amount
            new_user_summary.save()

        return response

    def destroy(self, request, *args, **kwargs):
        """
        Override destroy para garantir que exclusões via API também atualizem o resumo.
        """
        instance = self.get_object()

        if instance.user != request.user:
            raise PermissionDenied("Você não tem permissão para deletar esta transação.")
        
        # Se for uma parcela de dívida, pode precisar atualizar o status da parcela
        if instance.installment:
            installment = instance.installment
            installment.paid = False
            installment.save()
            
            # Verifica se precisa atualizar o status da dívida
            debt = installment.debt
            all_installments = debt.debtinstallment_set.all()
            all_paid = all(inst.paid for inst in all_installments)
            
            if not all_paid and debt.paid_off:
                debt.paid_off = False
                debt.save()

        return super().destroy(request, *args, **kwargs)

    def perform_create(self, serializer):
        """
        Override perform_create para validações adicionais se necessário
        """
        user = self.request.user
        category = serializer.validated_data.get("category")

        # Garante que a categoria pertence ao usuário
        if category and category.user != user:
            raise ValidationError("A categoria não pertence ao usuário.")
        
        instance = serializer.save(user=user)
        
        # Se for uma transação de parcela, atualiza o status da parcela
        if instance.installment:
            installment = instance.installment
            installment.paid = True
            installment.save()
            
            # Verifica se todas as parcelas estão pagas para marcar a dívida como paga
            debt = installment.debt
            all_installments = debt.debtinstallment_set.all()
            all_paid = all(inst.paid for inst in all_installments)
            
            if all_paid and not debt.paid_off:
                debt.paid_off = True
                debt.save()

    def get_queryset(self):
        """
        Override get_queryset para otimizações de query se necessário
        """
        # Só retorna transações do usuário autenticado
        return Transaction.objects.filter(user=self.request.user).select_related(
            'user', 'category', 'debt', 'installment'
        )