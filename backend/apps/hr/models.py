import hashlib
import hmac
import os

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from apps.organization.models import Department, EmployeeProfile
from apps.projects.vault import SecretsUnavailable, decrypt, encrypt

from .document_storage import EmployeeDocumentStorage, applicant_attachment_path, employee_document_path, exit_document_path


def _master_secret():
    key = getattr(settings, "SECRETS_ENCRYPTION_KEY", "") or os.environ.get("SECRETS_ENCRYPTION_KEY", "")
    if not key:
        raise SecretsUnavailable()
    return key.encode() if isinstance(key, str) else key


def normalize_identifier(value):
    """Spaces removed and upper-cased, so 'a001 234 b' and 'A001234B' count as the same number."""
    return "".join(str(value or "").split()).upper()


def blind_index(value):
    """A keyed hash that can only answer 'is this number already on file?'. It cannot be reversed."""
    normalized = normalize_identifier(value)
    if not normalized:
        return ""
    key = hashlib.sha256(b"hr-blind-index:" + _master_secret()).digest()
    return hmac.new(key, normalized.encode(), hashlib.sha256).hexdigest()


class Position(models.Model):
    """A job position, for example 'Software Engineer', optionally inside one department."""

    title = models.CharField(max_length=120)
    department = models.ForeignKey(
        Department, null=True, blank=True, on_delete=models.SET_NULL, related_name="positions"
    )
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["title"]
        constraints = [
            models.UniqueConstraint(fields=["title", "department"], name="unique_position_per_department"),
            models.UniqueConstraint(
                fields=["title"],
                condition=Q(department__isnull=True),
                name="unique_position_without_department",
            ),
        ]

    def __str__(self):
        return f"{self.title} ({self.department})" if self.department_id else self.title

    @property
    def position_code(self):
        return f"POS-{self.pk:06d}" if self.pk is not None else None


class PositionCapacity(models.Model):
    """Each row records a new authorization. No row or a null limit means unspecified."""
    position = models.ForeignKey(Position, on_delete=models.PROTECT, related_name="capacity_revisions")
    version = models.PositiveIntegerField()
    authorized_headcount = models.PositiveIntegerField(null=True, blank=True)
    reason = models.CharField(max_length=500)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(fields=["position", "version"], name="hr_capacity_position_version"),
            models.CheckConstraint(condition=Q(version__gte=1), name="hr_capacity_positive_version"),
            models.CheckConstraint(condition=~Q(reason=""), name="hr_capacity_reason_required"),
        ]


class EmploymentRecord(models.Model):
    """
    One dated change to how a person is employed. History is only ever added to: to fix a
    mistake, add a newer record with the reason 'correction'.
    The record with the latest effective date on or before a day (the later entry wins a tie)
    is the person's employment on that day.
    """

    class Reason(models.TextChoices):
        HIRED = "hired", "Hired"
        PROMOTION = "promotion", "Promotion"
        TRANSFER = "transfer", "Transfer"
        SUPERVISOR = "supervisor", "Supervisor change"
        POSITION = "position", "Position assignment"
        STATUS_CHANGE = "status_change", "Status change"
        CONTRACT_CHANGE = "contract_change", "Contract change"
        CORRECTION = "correction", "Correction"
        LEFT = "left", "Left the company"

    employee = models.ForeignKey(
        EmployeeProfile, on_delete=models.CASCADE, related_name="employment_records"
    )
    effective_from = models.DateField()
    department = models.ForeignKey(
        Department, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    position = models.ForeignKey(
        Position, null=True, blank=True, on_delete=models.SET_NULL, related_name="employment_records"
    )
    supervisor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    employment_type = models.CharField(
        max_length=20,
        choices=EmployeeProfile.EmploymentType.choices,
        default=EmployeeProfile.EmploymentType.FULL_TIME,
    )
    status = models.CharField(
        max_length=20,
        choices=EmployeeProfile.EmploymentStatus.choices,
        default=EmployeeProfile.EmploymentStatus.ACTIVE,
    )
    reason = models.CharField(max_length=20, choices=Reason.choices)
    note = models.TextField(blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-effective_from", "-id"]
        indexes = [models.Index(fields=["employee", "effective_from"])]

    def clean(self):
        if self.supervisor_id and self.supervisor_id == self.employee.user_id:
            raise ValidationError({"supervisor": "A person cannot supervise themselves."})

    def __str__(self):
        return f"{self.employee.employee_id} from {self.effective_from}"


SECRET_FIELDS = ("national_id", "kra_pin", "nssf_number", "sha_number", "bank_account_number")
HASHED_FIELDS = ("national_id", "kra_pin")


class EmployeePrivate(models.Model):
    """
    Protected personal details, one row per employee.
    Numbers are stored only as ciphertext (plus the last four characters for masked display).
    Always go through set_secret, get_secret and masked, so no serializer or log can show a number.
    """

    employee = models.OneToOneField(
        EmployeeProfile, on_delete=models.CASCADE, related_name="private"
    )

    national_id_enc = models.TextField(blank=True, default="")
    national_id_last4 = models.CharField(max_length=4, blank=True, default="")
    national_id_hash = models.CharField(max_length=64, blank=True, default="", db_index=True)

    kra_pin_enc = models.TextField(blank=True, default="")
    kra_pin_last4 = models.CharField(max_length=4, blank=True, default="")
    kra_pin_hash = models.CharField(max_length=64, blank=True, default="", db_index=True)

    nssf_number_enc = models.TextField(blank=True, default="")
    nssf_number_last4 = models.CharField(max_length=4, blank=True, default="")

    sha_number_enc = models.TextField(blank=True, default="")
    sha_number_last4 = models.CharField(max_length=4, blank=True, default="")

    bank_name = models.CharField(max_length=100, blank=True)
    bank_branch = models.CharField(max_length=100, blank=True)
    bank_account_name = models.CharField(max_length=150, blank=True)
    bank_account_number_enc = models.TextField(blank=True, default="")
    bank_account_number_last4 = models.CharField(max_length=4, blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["national_id_hash"],
                condition=~Q(national_id_hash=""),
                name="unique_private_national_id",
            ),
            models.UniqueConstraint(
                fields=["kra_pin_hash"],
                condition=~Q(kra_pin_hash=""),
                name="unique_private_kra_pin",
            ),
        ]

    def __str__(self):
        return f"Private details of {self.employee.employee_id}"

    def set_secret(self, name, value):
        if name not in SECRET_FIELDS:
            raise ValueError(f"{name} is not a protected field.")
        cleaned = str(value or "").strip()
        if not cleaned:
            setattr(self, f"{name}_enc", "")
            setattr(self, f"{name}_last4", "")
            if name in HASHED_FIELDS:
                setattr(self, f"{name}_hash", "")
            return
        setattr(self, f"{name}_enc", encrypt(cleaned))
        setattr(self, f"{name}_last4", normalize_identifier(cleaned)[-4:])
        if name in HASHED_FIELDS:
            setattr(self, f"{name}_hash", blind_index(cleaned))

    def get_secret(self, name):
        if name not in SECRET_FIELDS:
            raise ValueError(f"{name} is not a protected field.")
        token = getattr(self, f"{name}_enc")
        return decrypt(token) if token else ""

    def masked(self, name):
        if name not in SECRET_FIELDS:
            raise ValueError(f"{name} is not a protected field.")
        last4 = getattr(self, f"{name}_last4")
        return f"\u2022\u2022\u2022\u2022 {last4}" if last4 else ""

    @classmethod
    def with_identifier(cls, name, value):
        """People already holding this national ID or KRA PIN (for the duplicate check)."""
        if name not in HASHED_FIELDS:
            raise ValueError(f"{name} cannot be searched.")
        digest = blind_index(value)
        if not digest:
            return cls.objects.none()
        return cls.objects.filter(**{f"{name}_hash": digest})


class NextOfKin(models.Model):
    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="next_of_kin")
    full_name = models.CharField(max_length=120)
    relationship = models.CharField(max_length=80)
    phone = models.CharField(max_length=30)
    alternative_phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=300, blank=True)
    is_primary = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_primary", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee"], condition=Q(is_primary=True), name="hr_one_primary_kin"
            ),
        ]


class SensitiveAccessLog(models.Model):
    """A record of access to protected employee data, without the revealed value."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    employee = models.ForeignKey(
        EmployeeProfile, null=True, on_delete=models.SET_NULL, related_name="sensitive_access_logs"
    )
    kind = models.CharField(max_length=60, help_text="The category of data that was viewed.")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["employee", "-created_at"])]


class LeaveType(models.Model):
    code = models.SlugField(max_length=50, primary_key=True)
    name = models.CharField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]


class LeavePolicy(models.Model):
    class DayCount(models.TextChoices):
        CALENDAR = "calendar", "Calendar days"
        WORKING = "working", "Working days (Monday to Friday)"

    leave_type = models.ForeignKey(LeaveType, on_delete=models.CASCADE, related_name="policies")
    effective_from = models.DateField()
    day_count = models.CharField(max_length=10, choices=DayCount.choices)
    employment_types = models.JSONField(default=list, blank=True)
    annual_allowance_days = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-effective_from"]
        constraints = [
            models.UniqueConstraint(fields=["leave_type", "effective_from"], name="hr_unique_leave_policy_date")
        ]

    def applies_to(self, employee):
        return not self.employment_types or employee.employment_type in self.employment_types

    def count_days(self, start, end):
        return count_leave_days(start, end, self.day_count)


def count_leave_days(start, end, day_count):
    span = (end - start).days + 1
    if day_count == LeavePolicy.DayCount.WORKING:
        weeks, remainder = divmod(span, 7)
        return weeks * 5 + sum((start.weekday() + offset) % 7 < 5 for offset in range(remainder))
    return span


class TimeOffRequest(models.Model):
    class Status(models.TextChoices):
        WAITING = "waiting_for_approval", "Waiting for approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="time_off_requests")
    start_date = models.DateField()
    end_date = models.DateField()
    leave_type = models.CharField(max_length=50, blank=True, db_default="")
    leave_type_name = models.CharField(max_length=80, blank=True, db_default="")
    charged_days = models.PositiveIntegerField(null=True, blank=True)
    day_count = models.CharField(max_length=10, choices=LeavePolicy.DayCount.choices, db_default="calendar")
    reason = models.CharField(max_length=500, blank=True, db_default="")
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.WAITING)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)

    @property
    def days(self):
        return self.charged_days if self.charged_days is not None else (self.end_date - self.start_date).days + 1

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gte=models.F("start_date")), name="hr_time_off_dates_in_order"
            ),
        ]


class LeaveNotification(models.Model):
    class Kind(models.TextChoices):
        REVIEW_TEAM = "review_team", "Team leave to review"
        REVIEW_HR = "review_hr", "Leave for HR to review"
        APPROVED = "approved", "Leave approved"
        DECLINED = "declined", "Leave declined"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="leave_notifications",
    )
    request = models.ForeignKey(TimeOffRequest, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["recipient", "read_at"])]
        constraints = [
            models.UniqueConstraint(fields=["recipient", "request", "kind"], name="hr_unique_leave_notification"),
        ]


class AttendanceRecord(models.Model):
    class Source(models.TextChoices):
        MANUAL = "manual", "Entered manually"

    employee = models.ForeignKey(
        EmployeeProfile, on_delete=models.CASCADE, related_name="attendance_records",
    )
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField()
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def duration_seconds(self):
        return int((self.ended_at - self.started_at).total_seconds())

    class Meta:
        ordering = ["-started_at", "-pk"]
        indexes = [models.Index(fields=["employee", "started_at"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(ended_at__gt=models.F("started_at")), name="hr_attendance_end_after_start",
            ),
        ]


class EmployeeDocument(models.Model):
    class Category(models.TextChoices):
        CONTRACT = "contract", "Contract"
        LETTER = "letter", "Letter"
        CERTIFICATE = "certificate", "Certificate"
        OTHER = "other", "Other document"

    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="documents")
    title = models.CharField(max_length=150)
    category = models.CharField(max_length=20, choices=Category.choices)
    file = models.FileField(storage=EmployeeDocumentStorage(), upload_to=employee_document_path)
    original_name = models.CharField(max_length=255)
    expires_on = models.DateField(null=True, blank=True)
    visible_to_employee = models.BooleanField(default=False)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]


class EmploymentChangeRequest(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        CANCELLED = "cancelled", "Cancelled"

    employee = models.ForeignKey(EmployeeProfile, on_delete=models.PROTECT, related_name="change_requests")
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    @property
    def reference(self):
        return f"EC-{self.pk:06d}"

    class Meta:
        ordering = ["-updated_at", "-pk"]
        indexes = [models.Index(fields=["employee", "requester", "status"], name="hr_change_owner_status")]
        constraints = [
            models.CheckConstraint(condition=Q(version__gte=1), name="hr_change_version_positive"),
            models.CheckConstraint(
                condition=Q(status="draft", cancelled_at__isnull=True) | Q(status="cancelled", cancelled_at__isnull=False),
                name="hr_change_cancellation_state",
            ),
        ]


class EmploymentChangeRevision(models.Model):
    class Kind(models.TextChoices):
        PROMOTION = "promotion", "Promotion"
        TRANSFER = "transfer", "Department transfer"
        SUPERVISOR = "supervisor", "Supervisor change"
        TYPE = "employment_type", "Employment type change"
        POSITION = "position", "Position assignment"

    request = models.ForeignKey(EmploymentChangeRequest, on_delete=models.PROTECT, related_name="revisions")
    number = models.PositiveIntegerField()
    kind = models.CharField(max_length=20, choices=Kind.choices)
    effective_from = models.DateField()
    base_record = models.ForeignKey(EmploymentRecord, on_delete=models.PROTECT, related_name="+")
    justification = models.TextField(max_length=2000)
    proposal = models.JSONField()
    comparison = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(fields=["request", "number"], name="hr_change_revision_number"),
        ]


class EmploymentChangeEvidence(models.Model):
    revision = models.ForeignKey(EmploymentChangeRevision, on_delete=models.PROTECT, related_name="evidence")
    document = models.ForeignKey(EmployeeDocument, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["revision", "document"], name="hr_change_revision_document"),
        ]


class EmploymentApprovalRoute(models.Model):
    """Historical routing metadata for submissions created before permission-based review."""
    role = models.ForeignKey("accounts.Role", null=True, on_delete=models.PROTECT, related_name="+")
    primary = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    alternate = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    configured_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(role__isnull=True, primary__isnull=False) |
                Q(role__isnull=False, primary__isnull=True, alternate__isnull=True),
                name="hr_route_one_target",
            ),
            models.CheckConstraint(condition=~Q(primary=models.F("alternate")), name="hr_distinct_route_users"),
        ]


class EmploymentSubmission(models.Model):
    revision = models.OneToOneField(EmploymentChangeRevision, on_delete=models.PROTECT, related_name="submission")
    route = models.ForeignKey(EmploymentApprovalRoute, null=True, on_delete=models.PROTECT, related_name="+")
    approver = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    skipped_primary = models.BooleanField(default=False)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-pk"]


class EmploymentDecision(models.Model):
    class Outcome(models.TextChoices):
        APPROVED = "approved", "Approved"
        RETURNED = "returned", "Returned for correction"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    submission = models.OneToOneField(EmploymentSubmission, on_delete=models.PROTECT, related_name="decision")
    permission_review = models.BooleanField(default=False, db_default=False)
    admin_override = models.BooleanField(default=False, db_default=False)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    outcome = models.CharField(max_length=16, choices=Outcome.choices)
    comment = models.TextField(max_length=2000, blank=True)
    decided_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(admin_override=False) | (~Q(comment="") & ~Q(outcome="withdrawn")),
                name="hr_override_requires_reason",
            ),
            models.CheckConstraint(
                condition=Q(outcome__in=["approved", "withdrawn"]) |
                (Q(outcome__in=["returned", "rejected"]) & ~Q(comment="")),
                name="hr_decision_valid_feedback",
            ),
        ]


class EmploymentReviewHold(models.Model):
    """Only one pending or approved-but-unapplied employment change per employee."""
    employee = models.OneToOneField(EmployeeProfile, on_delete=models.PROTECT, related_name="+")
    submission = models.OneToOneField(EmploymentSubmission, on_delete=models.PROTECT, related_name="hold")


class EmploymentApplicationAttempt(models.Model):
    """One execution outcome. Technical errors and personal data stay out of this log."""
    class Result(models.TextChoices):
        APPLIED = "applied", "Applied"
        BLOCKED = "blocked", "Review required"
        FAILED = "failed", "Failed"

    submission = models.ForeignKey(EmploymentSubmission, on_delete=models.PROTECT, related_name="attempts")
    record = models.OneToOneField(EmploymentRecord, null=True, on_delete=models.PROTECT, related_name="+")
    result = models.CharField(max_length=12, choices=Result.choices)
    source = models.CharField(max_length=12, choices=[("approval", "Approval"), ("command", "Command"), ("retry", "Retry")])
    code = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["submission"], condition=Q(result="applied"), name="hr_apply_submission_once",
            ),
            models.CheckConstraint(
                condition=(Q(result="applied", record__isnull=False, code="") |
                           (Q(result__in=["blocked", "failed"], record__isnull=True) & ~Q(code=""))),
                name="hr_apply_outcome_record",
            ),
        ]


class EmploymentContract(models.Model):
    class Kind(models.TextChoices):
        PERMANENT = "permanent", "Permanent"
        FIXED_TERM = "fixed_term", "Fixed-term"
        INTERNSHIP = "internship", "Internship"
        CONTRACTOR = "contractor", "Contractor"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        ACTIVE = "active", "Active"
        EXPIRED = "expired", "Expired"

    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="contracts")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    signed_document = models.ForeignKey(
        EmployeeDocument, on_delete=models.SET_NULL, null=True, blank=True, related_name="contracts",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def status(self):
        today = timezone.localdate()
        if self.start_date > today:
            return self.Status.SCHEDULED
        if self.end_date is not None and self.end_date < today:
            return self.Status.EXPIRED
        return self.Status.ACTIVE

    class Meta:
        ordering = ["-start_date", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__isnull=True) | Q(end_date__gte=models.F("start_date")),
                name="hr_contract_dates_in_order",
            ),
        ]


class Vacancy(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        ON_HOLD = "on_hold", "On hold"
        CLOSED = "closed", "Closed"

    title = models.CharField(max_length=150)
    department = models.ForeignKey(
        Department, on_delete=models.SET_NULL, null=True, blank=True, related_name="vacancies",
    )
    description = models.TextField(max_length=3000, blank=True)
    closes_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]


class Applicant(models.Model):
    class Stage(models.TextChoices):
        APPLIED = "applied", "Applied"
        INTERVIEW = "interview", "Interview"
        OFFER = "offer", "Offer"
        HIRED = "hired", "Hired"
        NOT_SELECTED = "not_selected", "Not selected"

    vacancy = models.ForeignKey(Vacancy, on_delete=models.SET_NULL, null=True, blank=True, related_name="applicants")
    name = models.CharField(max_length=150)
    email = models.EmailField(blank=True)
    stage = models.CharField(max_length=16, choices=Stage.choices, default=Stage.APPLIED)
    notes = models.TextField(max_length=2000, blank=True)
    email_import_key = models.CharField(max_length=64, null=True, blank=True, unique=True)
    email_subject = models.CharField(max_length=255, blank=True, db_default="")
    email_message = models.TextField(max_length=4000, blank=True, db_default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]


class ApplicantAttachment(models.Model):
    applicant = models.ForeignKey(Applicant, on_delete=models.CASCADE, related_name="attachments")
    original_name = models.CharField(max_length=255)
    file = models.FileField(storage=EmployeeDocumentStorage(), upload_to=applicant_attachment_path)


@receiver(post_delete, sender=EmployeeDocument)
@receiver(post_delete, sender=ApplicantAttachment)
def delete_private_document_file(sender, instance, using, **kwargs):
    if instance.file.name:
        transaction.on_commit(
            lambda: instance.file.storage.delete(instance.file.name), using=using, robust=True,
        )


class OnboardingTemplate(models.Model):
    name = models.CharField(max_length=150, unique=True)
    description = models.TextField(max_length=1000, blank=True, db_default="")
    category = models.CharField(max_length=80, default="General", db_default="General")
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(null=True, auto_now_add=True)
    updated_at = models.DateTimeField(null=True, auto_now=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]


class OnboardingTemplateTask(models.Model):
    template = models.ForeignKey(OnboardingTemplate, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=150)
    position = models.PositiveIntegerField()
    required = models.BooleanField(default=True, db_default=True)

    class Meta:
        ordering = ["position", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["template", "position"], name="hr_onboarding_template_position"),
        ]


class OnboardingChecklist(models.Model):
    employee = models.OneToOneField(EmployeeProfile, on_delete=models.CASCADE, related_name="onboarding_checklist")
    template = models.ForeignKey(OnboardingTemplate, on_delete=models.PROTECT, related_name="checklists")
    due_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class OnboardingTask(models.Model):
    checklist = models.ForeignKey(OnboardingChecklist, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=150)
    position = models.PositiveIntegerField()
    required = models.BooleanField(default=True, db_default=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["position", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["checklist", "position"], name="hr_onboarding_checklist_position"),
        ]


class OffboardingTemplate(models.Model):
    name = models.CharField(max_length=150, unique=True)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(null=True, auto_now=True)

    class Meta:
        ordering = ["name"]


class OffboardingGroup(models.TextChoices):
    HR = "hr", "HR"
    HANDOVER = "handover", "Handover"
    ADMINISTRATION = "administration", "Administration"
    IT = "it", "IT"
    FINANCE = "finance", "Finance"


class OffboardingTemplateTask(models.Model):
    template = models.ForeignKey(OffboardingTemplate, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=150)
    position = models.PositiveIntegerField()
    required = models.BooleanField(default=True)
    group = models.CharField(max_length=14, choices=OffboardingGroup.choices, default=OffboardingGroup.HR, db_default="hr")

    class Meta:
        ordering = ["position", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["template", "position"], name="hr_offboarding_template_position"),
        ]


class ExitCase(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    employee = models.ForeignKey(EmployeeProfile, on_delete=models.PROTECT, related_name="exit_cases")
    last_working_day = models.DateField()
    reason = models.TextField(max_length=1000, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee"], condition=Q(status="open"), name="hr_one_open_exit_case_per_employee",
            ),
        ]


class OffboardingChecklist(models.Model):
    exit_case = models.OneToOneField(ExitCase, on_delete=models.CASCADE, related_name="checklist")
    template = models.ForeignKey(OffboardingTemplate, on_delete=models.PROTECT, related_name="checklists")
    created_at = models.DateTimeField(auto_now_add=True)


class OffboardingTask(models.Model):
    checklist = models.ForeignKey(OffboardingChecklist, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=150)
    position = models.PositiveIntegerField()
    required = models.BooleanField(default=True)
    group = models.CharField(max_length=14, choices=OffboardingGroup.choices, default=OffboardingGroup.HR, db_default="hr")
    owner = models.ForeignKey(EmployeeProfile, on_delete=models.SET_NULL, null=True, blank=True, related_name="offboarding_tasks")
    due_date = models.DateField(null=True, blank=True)
    notes = models.TextField(max_length=2000, blank=True, db_default="")
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["position", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["checklist", "position"], name="hr_offboarding_checklist_position"),
        ]


class ExitCaseEvent(models.Model):
    exit_case = models.ForeignKey(ExitCase, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    actor_name = models.CharField(max_length=255)
    action = models.CharField(max_length=24)
    task_title = models.CharField(max_length=150, blank=True)
    note = models.TextField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]


class ExitDocument(models.Model):
    exit_case = models.ForeignKey(ExitCase, on_delete=models.PROTECT, related_name="documents")
    original_name = models.CharField(max_length=255)
    file = models.FileField(storage=EmployeeDocumentStorage(), upload_to=exit_document_path)
    created_at = models.DateTimeField(auto_now_add=True)
