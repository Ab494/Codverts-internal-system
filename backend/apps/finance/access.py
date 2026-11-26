"""Who may see and change which invoices. All the visibility rules live here."""

from django.db.models import Q

from apps.accounts.permissions import has_code

from .models import Invoice

# Holding any of these shows every invoice: the universal view right, and the people who run the process.
SEES_ALL = (
    "finance.access_invoices",
    "finance.approve_invoice",
    "finance.cancel_invoice",
    "finance.edit_invoice",
    "finance.delete_invoice",
)


def sees_all_invoices(user):
    return any(has_code(user, code) for code in SEES_ALL)


def visible_invoices(user, queryset=None):
    """
    The invoices a user may see. Without the universal right, a user sees the invoices they created, and
    (for payment roles) every invoice that is no longer a draft.
    """
    queryset = Invoice.objects.all() if queryset is None else queryset
    if sees_all_invoices(user):
        return queryset
    allowed = Q(created_by=user)
    if has_code(user, "finance.access_payments") or has_code(user, "finance.record_payment"):
        allowed |= ~Q(status=Invoice.Status.DRAFT)
    return queryset.filter(allowed)


def may_modify(user, invoice, wider_code):
    """The wider right changes any invoice; a creator may also change their own drafts."""
    if has_code(user, wider_code):
        return True
    return (
        invoice.status == Invoice.Status.DRAFT
        and has_code(user, "finance.create_invoice")
        and invoice.created_by_id == user.id
    )
