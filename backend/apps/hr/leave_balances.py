from collections import Counter, defaultdict
from datetime import date

from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.organization.models import EmployeeProfile

from .leave_policies import leave_types_with_effective_rules
from .models import TimeOffRequest, count_leave_days


def calculate_leave_balances(employee, as_of):
    year_start = date(as_of.year, 1, 1)
    year_end = date(as_of.year, 12, 31)
    waiting = TimeOffRequest.Status.WAITING
    approved = TimeOffRequest.Status.APPROVED
    requests = employee.time_off_requests.filter(
        start_date__lte=year_end, end_date__gte=year_start, status__in=[waiting, approved],
    )
    totals = defaultdict(Counter)
    names = {}
    for item in requests:
        start = max(item.start_date, year_start)
        end = min(item.end_date, year_end)
        days = item.days if (start, end) == (item.start_date, item.end_date) else count_leave_days(
            start, end, item.day_count,
        )
        if days:
            totals[item.leave_type][item.status] += days
            names.setdefault(item.leave_type, item.leave_type_name or item.leave_type or "Unspecified leave")

    balances = []
    for item in leave_types_with_effective_rules(as_of):
        rule = item.effective_rules[0] if item.effective_rules else None
        allowance = rule.annual_allowance_days if rule and rule.applies_to(employee) else None
        if item.code not in totals and (not item.is_active or allowance is None):
            continue
        days = totals.pop(item.code, Counter())
        balances.append(balance_row(item.code, item.name, allowance, days[approved], days[waiting]))

    for code, days in totals.items():
        balances.append(balance_row(code, names[code], None, days[approved], days[waiting]))
    return sorted(balances, key=lambda item: item["name"].casefold())


def balance_row(code, name, allowance, approved, pending):
    return {
        "code": code,
        "name": name,
        "allowance": allowance,
        "approved": approved,
        "pending": pending,
        "remaining": allowance - approved if allowance is not None else None,
    }


class LeaveBalanceSerializer(serializers.Serializer):
    code = serializers.CharField(allow_blank=True)
    name = serializers.CharField()
    allowance = serializers.IntegerField(allow_null=True)
    approved = serializers.IntegerField()
    pending = serializers.IntegerField()
    remaining = serializers.IntegerField(allow_null=True)


class MyLeaveBalancesSerializer(serializers.Serializer):
    year = serializers.IntegerField()
    balances = LeaveBalanceSerializer(many=True)


@method_decorator(never_cache, name="dispatch")
class MyLeaveBalancesView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = MyLeaveBalancesSerializer

    def get(self, request):
        employee = get_object_or_404(EmployeeProfile, user=request.user)
        today = timezone.localdate()
        data = {"year": today.year, "balances": calculate_leave_balances(employee, today)}
        return Response(self.get_serializer(data).data)
