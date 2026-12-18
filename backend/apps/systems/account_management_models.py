import uuid

from django.conf import settings
from django.db import models


class DeploymentAccountGrant(models.Model):
    deployment = models.ForeignKey("systems.Deployment", on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    can_request = models.BooleanField(default=False)
    can_approve = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["deployment", "user"], name="systems_unique_account_grant")]


class ManagedDeploymentAccount(models.Model):
    deployment = models.ForeignKey("systems.Deployment", on_delete=models.PROTECT)
    remote_id = models.CharField(max_length=255)
    display_name = models.CharField(max_length=255)
    enabled = models.BooleanField(default=False)
    eligible_admin = models.BooleanField(default=False)
    protected = models.BooleanField(default=True)
    is_rotation_account = models.BooleanField(db_default=False)
    can_manage_staff_access = models.BooleanField(db_default=False)
    verified_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["deployment", "remote_id"], name="systems_unique_remote_account")]


class AdminResetRequest(models.Model):
    class Status(models.TextChoices):
        AUTHORIZED = "authorized", "Authorized"
        AWAITING_APPROVAL = "awaiting_approval", "Awaiting approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(ManagedDeploymentAccount, on_delete=models.PROTECT)
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    idempotency_key = models.UUIDField()
    reason = models.CharField(max_length=500)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.AWAITING_APPROVAL)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+", null=True)
    decided_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [models.UniqueConstraint(fields=["requester", "idempotency_key"], name="systems_unique_reset_key")]


class AdminResetEvent(models.Model):
    request = models.ForeignKey(AdminResetRequest, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True)
    action = models.CharField(max_length=24)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]


class AdminResetAuthenticationLimit(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    window_started = models.DateTimeField()
    failures = models.PositiveSmallIntegerField(default=0)


class DeploymentAccountDiscoveryState(models.Model):
    deployment = models.OneToOneField("systems.Deployment", on_delete=models.PROTECT)
    environment_url = models.URLField()
    installation_id = models.CharField(max_length=80)
    last_started_at = models.DateTimeField()


class DeploymentConnectorCredentials(models.Model):
    deployment = models.OneToOneField("systems.Deployment", on_delete=models.CASCADE)
    encrypted_credentials = models.TextField(editable=False)
    last_checked_at = models.DateTimeField(null=True)
    check_failed = models.BooleanField(default=False, db_default=False)


class AdminResetDispatch(models.Model):
    request = models.OneToOneField(AdminResetRequest, on_delete=models.PROTECT, related_name="dispatch")
    encrypted_password = models.TextField(blank=True, default="", editable=False)
    installation_id = models.CharField(max_length=80)
    environment_url = models.URLField()
    remote_id = models.CharField(max_length=255)
    remote_status = models.CharField(max_length=24, blank=True, db_default="")
    checked_at = models.DateTimeField(null=True)
    next_attempt_at = models.DateTimeField(null=True, db_index=True)
    lease_token = models.UUIDField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)


class StaffAccessOperation(models.Model):
    id = models.UUIDField(primary_key=True)
    account = models.ForeignKey(ManagedDeploymentAccount, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    enabled = models.BooleanField()
    reason = models.CharField(max_length=500)
    environment_url = models.URLField()
    installation_id = models.CharField(max_length=80)
    remote_id = models.CharField(max_length=255)
    outcome = models.CharField(max_length=24, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)


class BulkRotationRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    idempotency_key = models.UUIDField()
    reason = models.CharField(max_length=500)
    targets = models.JSONField()
    requires_approval = models.BooleanField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["requester", "idempotency_key"], name="systems_unique_bulk_rotation_key",
            ),
        ]


class BulkRotationTarget(models.Model):
    class State(models.TextChoices):
        QUEUED = "queued", "Queued"
        CHECKING = "checking", "Checking result"
        CHANGED = "password_changed", "Password changed"
        FAILED = "failed", "Failed"
        UNAVAILABLE = "unavailable", "Unavailable"
        UNCERTAIN = "needs_review", "Needs review"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    operation = models.ForeignKey(BulkRotationRequest, related_name="jobs", on_delete=models.PROTECT)
    account = models.ForeignKey(ManagedDeploymentAccount, on_delete=models.PROTECT)
    origin = models.URLField()
    installation = models.CharField(max_length=80)
    remote_id = models.CharField(max_length=255, blank=True, default="", editable=False)
    encrypted_password = models.TextField(editable=False)
    state = models.CharField(max_length=24, choices=State.choices, default=State.QUEUED)
    next_attempt_at = models.DateTimeField(null=True, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["operation", "account"], name="systems_unique_bulk_target"),
            models.UniqueConstraint(
                fields=["account"], condition=models.Q(state__in=["queued", "checking", "needs_review"]),
                name="systems_unique_active_bulk_target",
            ),
        ]


class ConnectionNotification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    deployment = models.ForeignKey("systems.Deployment", on_delete=models.CASCADE)
    failed = models.BooleanField()
    message = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True)

    class Meta:
        indexes = [models.Index(fields=["user", "read_at"])]


class DeploymentConnectionCode(models.Model):
    deployment = models.OneToOneField("systems.Deployment", on_delete=models.CASCADE)
    digest = models.CharField(max_length=64)
    encrypted_credentials = models.TextField()
    expires_at = models.DateTimeField()


class ManagedAdministratorEmail(models.Model):
    email = models.EmailField(max_length=254)
    label = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)
    is_default = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_default", "email"]
        constraints = [
            models.UniqueConstraint(
                models.functions.Lower("email"),
                name="systems_unique_admin_email",
            ),
            models.UniqueConstraint(
                fields=["is_default"],
                condition=models.Q(is_default=True),
                name="systems_single_default_admin_email",
            ),
            models.CheckConstraint(
                condition=models.Q(is_default=False) | models.Q(is_active=True),
                name="systems_default_admin_email_active",
            ),
        ]

    def __str__(self):
        return self.email


class AlternativeRotationTarget(models.Model):
    class State(models.TextChoices):
        QUEUED = "queued", "Queued"
        CHECKING = "checking", "Checking result"
        CHANGED = "password_changed", "Password changed"
        FAILED = "failed", "Failed"
        UNAVAILABLE = "unavailable", "Unavailable"
        UNCERTAIN = "needs_review", "Needs review"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    deployment = models.ForeignKey(
        "systems.Deployment",
        on_delete=models.PROTECT,
    )

    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
    )

    bulk_operation = models.ForeignKey(
        BulkRotationRequest,
        on_delete=models.PROTECT,
        related_name="alternative_jobs",
        null=True,
        blank=True,
    )

    idempotency_key = models.UUIDField(editable=False)

    installation_id = models.CharField(
        max_length=80,
        editable=False,
    )

    environment_url = models.URLField(editable=False)

    remote_id = models.CharField(
        max_length=255,
        editable=False,
    )

    administrator_email = models.EmailField(
        max_length=254,
        editable=False,
    )

    encrypted_password = models.TextField(editable=False)

    reason = models.CharField(max_length=500)

    authorized_at = models.DateTimeField(editable=False)

    state = models.CharField(
        max_length=24,
        choices=State.choices,
        default=State.QUEUED,
    )

    submitted_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)

    next_attempt_at = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
    )

    lease_token = models.UUIDField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

        constraints = [
            models.CheckConstraint(
                condition=(
                    ~models.Q(installation_id="")
                    & ~models.Q(environment_url="")
                    & ~models.Q(remote_id="")
                    & ~models.Q(administrator_email="")
                ),
                name="systems_alt_identity_required",
            ),
            models.CheckConstraint(
                condition=~models.Q(
                    administrator_email__iexact="codverts@gmail.com",
                ),
                name="systems_alt_excludes_shared_admin",
            ),
            models.UniqueConstraint(
                fields=[
                    "requester",
                    "idempotency_key",
                    "deployment",
                ],
                name="systems_unique_alt_rotation_key",
            ),
            models.UniqueConstraint(
                fields=["deployment", "remote_id"],
                condition=models.Q(
                    state__in=[
                        "queued",
                        "checking",
                        "needs_review",
                    ],
                ),
                name="systems_unique_active_alt_target",
            ),
            models.UniqueConstraint(
                models.F("deployment"),
                models.functions.Lower("administrator_email"),
                condition=models.Q(
                    state__in=[
                        "queued",
                        "checking",
                        "needs_review",
                    ],
                ),
                name="systems_unique_active_alt_email",
            ),
        ]


class PasswordVaultSession(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
    )
    session_digest = models.CharField(max_length=64, editable=False)
    token_digest = models.CharField(max_length=64, editable=False)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "session_digest"],
                name="systems_unique_vault_session",
            ),
        ]
