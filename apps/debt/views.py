from dateutil.relativedelta import relativedelta

from django.forms import ValidationError
from rest_framework import viewsets, filters
from django_filters.rest_framework import DjangoFilterBackend

from apps.user.models import UserFinanceSummary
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
    filterset_fields = ["user"]

    def _recalculate_installments(self, instance, installments_to_keep_paid=0):
        """Recria todas as parcelas baseado nos dados atuais da dívida"""
        # Remove parcelas existentes
        DebtInstallment.objects.filter(debt=instance).delete()
        
        # Calcula valor da parcela
        installment_value = instance.total_amount / instance.installment_count
        
        # Cria novas parcelas
        for i in range(instance.installment_count):
            # Se deve manter algumas parcelas como pagas (primeiras N parcelas)
            should_be_paid = (i < installments_to_keep_paid) or instance.paid_off
            
            DebtInstallment.objects.create(
                debt=instance,
                installment_number=i + 1,
                installment_amount=installment_value,
                due_date=instance.start_date + relativedelta(months=i),
                paid=should_be_paid
            )

    def _update_user_summary_for_debt_change(self, instance, old_total_amount, old_paid_status):
        """Atualiza o resumo financeiro do usuário baseado nas mudanças da dívida"""
        user_summary, _ = UserFinanceSummary.objects.get_or_create(user=instance.user)
        
        # Se estava pago e continua pago, ajusta pela diferença
        if old_paid_status and instance.paid_off:
            difference = instance.total_amount - old_total_amount
            user_summary.total_expense += difference
        
        # Se não estava pago e agora está pago
        elif not old_paid_status and instance.paid_off:
            user_summary.total_expense += instance.total_amount
        
        # Se estava pago e agora não está mais
        elif old_paid_status and not instance.paid_off:
            user_summary.total_expense -= old_total_amount
        
        user_summary.save()

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        old_total_amount = instance.total_amount
        old_installment_count = instance.installment_count
        old_start_date = instance.start_date
        old_paid_status = instance.paid_off

        response = super().update(request, *args, **kwargs)
        instance.refresh_from_db()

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
                
                # Reverte do resumo financeiro as parcelas que estavam pagas
                if installments_to_keep_paid > 0:
                    user_summary, _ = UserFinanceSummary.objects.get_or_create(user=instance.user)
                    total_paid = sum(i.installment_amount for i in paid_installments)
                    user_summary.total_expense -= total_paid
                    user_summary.save()
            
            elif old_paid_status and not instance.paid_off:
                # Se estava totalmente paga e agora não está mais
                user_summary, _ = UserFinanceSummary.objects.get_or_create(user=instance.user)
                user_summary.total_expense -= old_total_amount
                user_summary.save()

            # Recria as parcelas mantendo o status de pagamento apropriado
            self._recalculate_installments(instance, installments_to_keep_paid)
            
            # Se a dívida está marcada como totalmente paga, atualiza o resumo
            if instance.paid_off:
                user_summary, _ = UserFinanceSummary.objects.get_or_create(user=instance.user)
                user_summary.total_expense += instance.total_amount
                user_summary.save()
            elif installments_to_keep_paid > 0:
                # Se não está totalmente paga mas tem parcelas pagas, adiciona elas de volta
                user_summary, _ = UserFinanceSummary.objects.get_or_create(user=instance.user)
                new_installment_value = instance.total_amount / instance.installment_count
                total_to_add = new_installment_value * installments_to_keep_paid
                user_summary.total_expense += total_to_add
                user_summary.save()
        
        else:
            # Se não houve mudança estrutural, apenas atualiza o resumo financeiro
            self._update_user_summary_for_debt_change(instance, old_total_amount, old_paid_status)

        return response

    def perform_create(self, serializer):
        instance = serializer.save()
        user_summary, _ = UserFinanceSummary.objects.get_or_create(user=instance.user)
        
        # Cria as parcelas
        self._recalculate_installments(instance)

        # Se já está marcado como pago, atualiza o resumo
        if instance.paid_off:
            user_summary.total_expense += instance.total_amount
            user_summary.save()

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        user_summary, _ = UserFinanceSummary.objects.get_or_create(user=instance.user)

        # Se estava pago, reverte do resumo financeiro
        if instance.paid_off:
            user_summary.total_expense -= instance.total_amount
        else:
            # Se não estava totalmente paga, reverte apenas as parcelas pagas
            paid_installments = DebtInstallment.objects.filter(debt=instance, paid=True)
            if paid_installments.exists():
                total_paid = sum(i.installment_amount for i in paid_installments)
                user_summary.total_expense -= total_paid

        user_summary.save()
        return super().destroy(request, *args, **kwargs)


class DebtInstallmentViewSet(viewsets.ModelViewSet):
    queryset = DebtInstallment.objects.all()
    serializer_class = DebtInstallmentSerializer

    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
    ]
    filterset_fields = ["debt"]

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

    def update(self, request, *args, **kwargs):
        """Permite marcar/desmarcar parcelas individuais como pagas"""
        instance = self.get_object()
        was_paid = instance.paid

        response = super().update(request, *args, **kwargs)
        instance.refresh_from_db()

        # Só processa se houve mudança no status de pagamento
        if was_paid != instance.paid:
            user_summary, _ = UserFinanceSummary.objects.get_or_create(user=instance.debt.user)

            if instance.paid:
                # Marcou como pago
                user_summary.total_expense += instance.installment_amount
            else:
                # Desmarcou como pago
                user_summary.total_expense -= instance.installment_amount

            user_summary.save()
            
            # Verifica se precisa atualizar o status da dívida pai
            self._check_and_update_debt_status(instance.debt)
        
        return response

    def destroy(self, request, *args, **kwargs):
        """Permite exclusão manual de parcelas (se necessário)"""
        instance = self.get_object()
        debt = instance.debt
        user_summary, _ = UserFinanceSummary.objects.get_or_create(user=instance.debt.user)

        # Se a parcela estava paga, reverte do resumo financeiro
        if instance.paid:
            user_summary.total_expense -= instance.installment_amount
            user_summary.save()

        response = super().destroy(request, *args, **kwargs)
        
        # Verifica se precisa atualizar o status da dívida pai
        self._check_and_update_debt_status(debt)
        
        return response

    def perform_create(self, serializer):
        # Bloqueia criação manual de parcelas
        raise ValidationError("Parcelas devem ser criadas através da Debt")