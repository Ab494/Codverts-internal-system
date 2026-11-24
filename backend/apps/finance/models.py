from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.clients.models import Client
from apps.projects.models import Project
from apps.sales.models import SalesOrder


class Invoice(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        UNPAID = "unpaid", "Unpaid"
        PARTLY_PAID = "partly_paid", "Partly Paid"
        PAID = "paid", "Paid"
        OVERDUE = "overdue", "Overdue"
        CANCELLED = "cancelled", "Cancelled"

    class InvoiceType(models.TextChoices):
        NEW_SYSTEM = "new_system", "New system"
        UPGRADE = "upgrade", "Upgrade"
        SERVER_RENEWAL = "server_renewal", "Server renewal"
        ANNUAL_RENEWAL = "annual_renewal", "Annual renewal"
        OTHER = "other", "Other"

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="invoices")
    project = models.ForeignKey(
        Project, null=True, blank=True, on_delete=models.SET_NULL, related_name="invoices"
    )
    sales_order = models.ForeignKey(
        SalesOrder, null=True, blank=True, on_delete=models.SET_NULL, related_name="invoices"
    )
    reference = models.CharField(max_length=30, unique=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    invoice_type = models.CharField(
        max_length=20, choices=InvoiceType.choices, default=InvoiceType.OTHER
    )
    plan = models.ForeignKey(
        "RenewalPlan", null=True, blank=True, on_delete=models.SET_NULL, related_name="invoices"
    )
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)
    issue_date = models.DateField()
    due_date = models.DateField()
    tax_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0"))
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0"))
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-issue_date"]

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = self._generate_reference()
        super().save(*args, **kwargs)

    def _generate_reference(self):
        from django.utils import timezone

        year = timezone.now().year
        count = Invoice.objects.filter(created_at__year=year).count() + 1
        return f"INV-{year}-{count:04d}"

    @property
    def subtotal(self):
        return sum((item.line_total for item in self.items.all()), Decimal("0"))

    @property
    def discount_amount(self):
        return (self.subtotal * self.discount_percent / Decimal("100")).quantize(Decimal("0.01"))

    @property
    def tax_amount(self):
        taxable = self.subtotal - self.discount_amount
        return (taxable * self.tax_percent / Decimal("100")).quantize(Decimal("0.01"))

    @property
    def total(self):
        return self.subtotal - self.discount_amount + self.tax_amount

    @property
    def amount_paid(self):
        return sum((p.amount for p in self.payments.all()), Decimal("0"))

    @property
    def balance_due(self):
        return self.total - self.amount_paid

    def refresh_status(self):
        """
        Recompute status from payment totals and due date. Called after
        a payment is recorded or deleted.
        """
        from django.utils import timezone

        if self.status in (self.Status.CANCELLED, self.Status.DRAFT):
            return
        paid = self.amount_paid
        if paid <= 0:
            new_status = self.Status.UNPAID
        elif paid < self.total:
            new_status = self.Status.PARTLY_PAID
        else:
            new_status = self.Status.PAID

        if new_status != self.Status.PAID and self.due_date < timezone.now().date():
            new_status = self.Status.OVERDUE

        if new_status != self.status:
            self.status = new_status
            self.save(update_fields=["status", "updated_at"])

    def issue(self):
        """Move a draft to unpaid (or overdue when already past due). Lines are locked from here on."""
        if self.status != self.Status.DRAFT:
            raise ValueError("Only draft invoices can be issued.")
        self.status = self.Status.UNPAID
        self.save(update_fields=["status", "updated_at"])
        self.refresh_status()

    def __str__(self):
        return self.reference


class InvoiceItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="items")
    description = models.CharField(max_length=255)
    module = models.CharField(max_length=100, blank=True)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("1"))
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]

    @property
    def line_total(self):
        return self.quantity * self.unit_price

    def __str__(self):
        return f"{self.description} ({self.invoice.reference})"


class Payment(models.Model):
    class Method(models.TextChoices):
        MPESA = "mpesa", "M-Pesa"
        BANK_TRANSFER = "bank_transfer", "Bank Transfer"
        CASH = "cash", "Cash"
        CARD = "card", "Card"
        OTHER = "other", "Other"

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="payments")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=20, choices=Method.choices, default=Method.MPESA)
    reference = models.CharField(
        max_length=100, blank=True, help_text="Transaction code, receipt number, etc."
    )
    paid_on = models.DateField()
    notes = models.TextField(blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-paid_on"]

    def __str__(self):
        return f"KES {self.amount} on {self.invoice.reference}"


class RenewalPlan(models.Model):
    """A flat yearly fee billed to a client, usually for a large custom system."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        PAUSED = "paused", "Paused"
        ENDED = "ended", "Ended"

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="renewal_plans")
    project = models.ForeignKey(
        Project, null=True, blank=True, on_delete=models.SET_NULL, related_name="renewal_plans"
    )
    source_invoice = models.OneToOneField(
        Invoice, null=True, blank=True, on_delete=models.SET_NULL, related_name="started_plan"
    )
    name = models.CharField(max_length=150)
    annual_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        help_text="The fee for the next renewal, before tax.",
    )
    increase_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
        help_text="Added to the fee after each renewal invoice is generated.",
    )
    tax_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
    )
    covered_modules = models.TextField(blank=True, help_text="Printed on each renewal invoice, e.g. POS, Reports.")
    next_renewal_date = models.DateField(help_text="Start of the next service year.")
    notice_days = models.PositiveSmallIntegerField(
        default=30,
        validators=[MaxValueValidator(120)],
        help_text="How many days before the renewal date the draft invoice is generated.",
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["next_renewal_date"]

    def __str__(self):
        return self.name
