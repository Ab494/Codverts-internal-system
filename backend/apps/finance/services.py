from django.utils import timezone

from .models import Invoice


def refresh_overdue(today=None):
    """
    Mark unpaid and partly paid invoices past their due date as overdue.
    Returns how many invoices changed. Paid, cancelled and draft invoices are left alone.
    """
    today = today or timezone.now().date()
    return Invoice.objects.filter(
        status__in=[Invoice.Status.UNPAID, Invoice.Status.PARTLY_PAID],
        due_date__lt=today,
    ).update(status=Invoice.Status.OVERDUE, updated_at=timezone.now())
