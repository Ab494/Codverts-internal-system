from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.clients.models import Client
from apps.finance.models import Invoice, Payment
from apps.organization.models import EmployeeProfile
from apps.projects.models import Project, ProjectHandover, Task
from apps.sales.models import Lead, Quotation, SalesOrder

from .permissions import can_read_module

User = get_user_model()

OUTSTANDING_EXCLUDE = [
    Invoice.Status.DRAFT,
    Invoice.Status.PAID,
    Invoice.Status.CANCELLED,
]


def _month_starts(n=6):
    d = timezone.localdate().replace(day=1)
    out = []
    for _ in range(n):
        out.append(d)
        d = (d - timedelta(days=1)).replace(day=1)
    return list(reversed(out))


class DashboardSummaryView(APIView):
    """One call for the home page. Sections follow the caller's module access."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        data = {}

        if can_read_module(user, "clients"):
            data["clients"] = {
                "total": Client.objects.count(),
                "active": Client.objects.filter(status=Client.Status.ACTIVE).count(),
            }

        if can_read_module(user, "sales"):
            open_orders = SalesOrder.objects.filter(
                status__in=[
                    SalesOrder.Status.PENDING,
                    SalesOrder.Status.CONFIRMED,
                    SalesOrder.Status.IN_PROGRESS,
                ]
            )
            data["sales"] = {
                "open_leads": Lead.objects.exclude(
                    status__in=[Lead.Status.DISQUALIFIED, Lead.Status.CONVERTED]
                ).count(),
                "quotations_pending": Quotation.objects.filter(
                    status__in=[Quotation.Status.DRAFT, Quotation.Status.SENT]
                ).count(),
                "open_orders": open_orders.count(),
                "open_orders_value": str(
                    open_orders.aggregate(t=Sum("total_value"))["t"] or Decimal("0")
                ),
            }

        if can_read_module(user, "projects"):
            projects = Project.objects.select_related("client")
            data["projects"] = {
                "active": projects.filter(status=Project.Status.ACTIVE).count(),
                "on_hold": projects.filter(status=Project.Status.ON_HOLD).count(),
                "recent": [
                    {
                        "id": p.id,
                        "name": p.name,
                        "client_name": p.client.name if p.client else "",
                        "status": p.status,
                        "priority": p.priority,
                        "deadline": p.deadline,
                    }
                    for p in projects.order_by("-updated_at")[:5]
                ],
            }

        if can_read_module(user, "finance"):
            outstanding = Invoice.objects.exclude(
                status__in=OUTSTANDING_EXCLUDE
            ).prefetch_related("items", "payments")
            balance = Decimal("0")
            count = 0
            for inv in outstanding:
                count += 1
                balance += inv.balance_due

            months = _month_starts()
            rows = (
                Payment.objects.filter(paid_on__gte=months[0])
                .annotate(m=TruncMonth("paid_on"))
                .values("m")
                .annotate(total=Sum("amount"))
            )
            by_month = {(r["m"].year, r["m"].month): r["total"] for r in rows}

            recent = (
                Invoice.objects.select_related("client")
                .prefetch_related("items", "payments")
                .order_by("-created_at")[:5]
            )
            data["finance"] = {
                "outstanding_count": count,
                "outstanding_balance": str(balance),
                "overdue_count": Invoice.objects.filter(
                    status=Invoice.Status.OVERDUE
                ).count(),
                "revenue_by_month": [
                    {
                        "month": m.strftime("%b %Y"),
                        "total": str(by_month.get((m.year, m.month), Decimal("0"))),
                    }
                    for m in months
                ],
                "recent_invoices": [
                    {
                        "id": i.id,
                        "reference": i.reference,
                        "client_name": i.client.name,
                        "status": i.status,
                        "total": str(i.total),
                        "balance_due": str(i.balance_due),
                    }
                    for i in recent
                ],
            }

        if can_read_module(user, "technical"):
            data["handovers"] = {
                "waiting_for_me": ProjectHandover.objects.filter(
                    received_by=user, status=ProjectHandover.Status.HANDED_OVER
                ).count()
            }

        if can_read_module(user, "team"):
            data["team"] = {"total": EmployeeProfile.objects.count()}

        if can_read_module(user, "administration"):
            users = User.objects.filter(is_active=True)
            if not user.is_superuser:
                users = users.filter(is_superuser=False)
            week_ago = timezone.now() - timedelta(days=7)
            data["users"] = {
                "active": users.count(),
                "signed_in_7d": users.filter(last_login__gte=week_ago).count(),
            }
            data["recent_activity"] = [
                {
                    "id": a.id,
                    "action": a.action,
                    "model_label": a.model_label,
                    "object_repr": a.object_repr,
                    "actor": getattr(a.actor, "email", None),
                    "created_at": a.created_at,
                }
                for a in AuditLog.objects.select_related("actor").order_by("-created_at")[:8]
            ]

        today = timezone.localdate()
        mine = Task.objects.filter(assignee=user).exclude(status=Task.Status.DONE)
        can_open_tasks = can_read_module(user, "tasks")
        if can_open_tasks or mine.exists():
            week_end = today + timedelta(days=7)
            tasks = {
                "can_open": can_open_tasks,
                "mine": {
                    "open": mine.count(),
                    "due_today": mine.filter(due_date=today).count(),
                    "due_week": mine.filter(due_date__gte=today, due_date__lte=week_end).count(),
                    "overdue": mine.filter(due_date__lt=today).count(),
                    "blocked": mine.filter(status=Task.Status.BLOCKED).count(),
                    "recent": [
                        {
                            "id": t.id,
                            "title": t.title,
                            "project_name": t.project.name,
                            "status": t.status,
                            "priority": t.priority,
                            "due_date": t.due_date,
                            "progress": t.progress,
                            "is_overdue": t.is_overdue,
                        }
                        for t in mine.select_related("project").order_by("due_date", "-created_at")[:5]
                    ],
                },
            }
            if can_open_tasks:
                tasks["team_overdue"] = (
                    Task.objects.filter(due_date__lt=today)
                    .exclude(status=Task.Status.DONE)
                    .count()
                )
            data["tasks"] = tasks

        return Response(data)
