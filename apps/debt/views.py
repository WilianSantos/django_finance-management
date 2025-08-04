from dateutil.relativedelta import relativedelta
from datetime import date

from django.forms import ValidationError
from rest_framework import viewsets, filters
from rest_framework.exceptions import PermissionDenied
from django_filters.rest_framework import DjangoFilterBackend

from apps.transaction.models import Transaction
from .models import Debt, DebtInstallment
from .serializers import DebtSerializer, DebtInstallmentSerializer

class DebtViewSet(viewsets.ModelViewSet):
    queryset = Debt.objects.all()
    serializer_class = DebtSerializer

    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    ordering_fields = ["start_date"]

    def get_queryset(self):
        return Debt.objects.filter(user=self.request.user).select_related("user")

    def _recalculate_installments(self, instance, installments_to_keep_paid=0):
        """Recria todas as parcelas baseado nos dados atuais da dívida"""
        # Remove todas as transações antigas desta dívida primeiro
        for transaction in Transaction.objects.filter(debt=instance):
            transaction.delete()
        
        # Remove parcelas existentes
        DebtInstallment.objects.filter(debt=instance).delete()
        
        # Calcula valor da parcela
        installment_value = instance.total_amount / instance.installment_count
        date_today = date.today()
        
        # Cria novas parcelas
        for i in range(instance.installment_count):
            was_previously_paid = i < installments_to_keep_paid
            is_now_paid = was_previously_paid or instance.paid_off

            installment = DebtInstallment.objects.create(
                debt=instance,
                installment_number=i + 1,
                installment_amount=installment_value,
                due_date=instance.start_date + relativedelta(months=i),
                paid=is_now_paid
            )

            if is_now_paid and (instance.paid_off or not was_previously_paid):
                Transaction.objects.create(
                    user=instance.user,
                    type='expense',
                    amount=installment.installment_amount,
                    description=f'Parcela {installment.installment_number} de {instance.description}',
                    date=date_today,
                    debt=instance,
                    installment=installment
                )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()

        if instance.user != self.request.user:
            raise PermissionDenied("Você não tem permissão para editar essa divida.")
        
        old_total_amount = instance.total_amount
        old_installment_count = instance.installment_count
        old_start_date = instance.start_date
        old_paid_status = instance.paid_off

        response = super().update(request, *args, **kwargs)
        instance.refresh_from_db()

        if instance.user != self.request.user:
            raise PermissionDenied("Você não tem permissão para editar essa divida.")

        # Verifica se houve mudanças que requerem recriação das parcelas
        needs_installment_recalculation = (
            instance.total_amount != old_total_amount or
            instance.installment_count != old_installment_count or
            instance.start_date != old_start_date or 
            instance.paid_off != old_paid_status
        )

        if needs_installment_recalculation:
            installments_to_keep_paid = 0
            
            # Conta quantas parcelas estavam pagas ANTES de fazer qualquer mudança
            if not old_paid_status:  # Se a dívida não estava totalmente paga
                paid_installments = DebtInstallment.objects.filter(debt=instance, paid=True)
                installments_to_keep_paid = len(paid_installments)

            # Recria as parcelas mantendo o status de pagamento apropriado
            # O método _recalculate_installments já cuida das transações
            self._recalculate_installments(instance, installments_to_keep_paid)

        return response

    def perform_create(self, serializer):
        instance = serializer.save(user=self.request.user)
        self._recalculate_installments(instance)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()

        if instance.user != request.user:
            raise PermissionDenied("Você não tem permissão para excluir esta categoria.")
        
        # Remove todas as transações relacionadas à dívida
        # (o método delete() do Transaction já cuida do UserFinanceSummary)
        for transaction in Transaction.objects.filter(debt=instance):
            transaction.delete()
        
        return super().destroy(request, *args, **kwargs)


class DebtInstallmentViewSet(viewsets.ModelViewSet):
    queryset = DebtInstallment.objects.all()
    serializer_class = DebtInstallmentSerializer

    def _check_and_update_debt_status(self, debt):
        """Verifica se todas as parcelas estão pagas e atualiza o status da dívida"""
        all_installments = DebtInstallment.objects.filter(debt=debt)
        all_paid = all(installment.paid for installment in all_installments)
        
        if all_paid and not debt.paid_off:
            debt.paid_off = True
            debt.save()
        elif not all_paid and debt.paid_off:
            debt.paid_off = False
            debt.save()

    def get_queryset(self):
        return DebtInstallment.objects.filter(
            debt__user=self.request.user
        ).select_related("debt", "debt__user")

    def update(self, request, *args, **kwargs):
        """Permite marcar/desmarcar parcelas individuais como pagas"""
        instance = self.get_object()

        if instance.debt.user != request.user:
            raise PermissionDenied("Você não tem permissão para atualizar esta divida.")

        was_paid = instance.paid

        response = super().update(request, *args, **kwargs)
        instance.refresh_from_db()

        if instance.debt.user != request.user:
            raise PermissionDenied("Você não tem permissão para atualizar esta divida.")

        # Só processa se houve mudança no status de pagamento
        if was_paid != instance.paid:
            if instance.paid:
                # Marcou como pago - cria transação
                date_today = date.today()
                Transaction.objects.create(
                    user=instance.debt.user,
                    type='expense',
                    amount=instance.installment_amount,
                    description=f'Parcela {instance.installment_number} de {instance.debt.description}',
                    date=date_today, 
                    debt=instance.debt,
                    installment=instance
                )
            else:
                # Desmarcou como pago - remove transação
                for transaction in Transaction.objects.filter(installment=instance):
                    transaction.delete()
            
            # Verifica se precisa atualizar o status da dívida pai
            self._check_and_update_debt_status(instance.debt)
        
        return response

    def destroy(self, request, *args, **kwargs):
        """Permite exclusão manual de parcelas (se necessário)"""
        instance = self.get_object()
        debt = instance.debt

        if debt.user != request.user:
            raise PermissionDenied("Você não tem permissão para excluir esta divida.")
        
        # Remove transação associada se existir
        for transaction in Transaction.objects.filter(installment=instance):
            transaction.delete()

        response = super().destroy(request, *args, **kwargs)
        
        # Verifica se precisa atualizar o status da dívida pai
        self._check_and_update_debt_status(debt)
        
        return response

    def perform_create(self, serializer):
        # Bloqueia criação manual de parcelas
        raise ValidationError("Parcelas devem ser criadas através da Debt")