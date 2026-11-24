from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from .models import Invoice, InvoiceItem, RenewalPlan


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


def add_year(d):
    """The same day next year (29 Feb becomes 28 Feb)."""
    try:
        return d.replace(year=d.year + 1)
    except ValueError:
        return d.replace(year=d.year + 1, day=28)


def period_end(start):
    """Last day of the service year that begins on `start`."""
    return add_year(start) - timedelta(days=1)


@transaction.atomic
def generate_renewal(plan_id, today=None, force=False):
    """
    Create the next draft renewal invoice for a plan and move the plan one year on.
    Returns the invoice, or None when the plan is not active, or the renewal is not
    due yet (force allows it up to a year ahead).
    """
    today = today or timezone.now().date()
    plan = RenewalPlan.objects.select_for_update().get(pk=plan_id)
    if plan.status != RenewalPlan.Status.ACTIVE:
        return None
    start = plan.next_renewal_date
    if force:
        if start > today + timedelta(days=366):
            return None
    elif today < start - timedelta(days=plan.notice_days):
        return None

    amount = plan.annual_amount
    invoice = Invoice.objects.create(
        client=plan.client,
        project=plan.project,
        plan=plan,
        invoice_type=Invoice.InvoiceType.ANNUAL_RENEWAL,
        status=Invoice.Status.DRAFT,
        issue_date=today,
        due_date=max(start, today),
        tax_percent=plan.tax_percent,
        notes=f"Covers: {plan.covered_modules}" if plan.covered_modules else "",
        period_start=start,
        period_end=period_end(start),
        created_by=plan.created_by,
    )
    InvoiceItem.objects.create(
        invoice=invoice,
        description=f"Annual renewal: {plan.name}"[:255],
        quantity=Decimal("1"),
        unit_price=amount,
        sort_order=0,
    )
    plan.next_renewal_date = add_year(start)
    plan.annual_amount = (amount * (Decimal("100") + plan.increase_percent) / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    plan.save(update_fields=["next_renewal_date", "annual_amount", "updated_at"])
    return invoice


def generate_due(today=None):
    """Generate the renewal invoice of every active plan that is inside its notice window."""
    today = today or timezone.now().date()
    created = []
    for pk in RenewalPlan.objects.filter(status=RenewalPlan.Status.ACTIVE).values_list("pk", flat=True):
        invoice = generate_renewal(pk, today=today)
        if invoice is not None:
            created.append(invoice)
    return created
