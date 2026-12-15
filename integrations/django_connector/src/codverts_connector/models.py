from django.db import models


class RequestNonce(models.Model):
    fingerprint = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField(db_index=True)


class AdminResetOperation(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        PROCESSING = "processing", "Processing"
        LINK_SENT = "link_sent", "Link accepted by mail backend"
        PASSWORD_CHANGED = "password_changed", "Password changed"
        PASSWORD_REJECTED = "password_rejected", "Password rejected by policy"
        TARGET_INELIGIBLE = "target_ineligible", "Target ineligible"
        EXPIRED = "expired", "Expired"
        NEEDS_REVIEW = "needs_review", "Needs review"
        ACCESS_SUSPENDED = "access_suspended", "Access suspended"
        ACCESS_RESTORED = "access_restored", "Access restored"
        SUSPEND_INELIGIBLE = "suspend_ineligible", "Account cannot be suspended"
        RESTORE_INELIGIBLE = "restore_ineligible", "Account cannot be restored"

    installation_id = models.CharField(max_length=80)
    operation_id = models.UUIDField()
    remote_id = models.CharField(max_length=255)
    action = models.CharField(max_length=40, blank=True, default="")
    expected_email = models.EmailField(max_length=254, blank=True, default="")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED)
    created_epoch = models.PositiveBigIntegerField()
    claimed_epoch = models.PositiveBigIntegerField(null=True)
    finished_epoch = models.PositiveBigIntegerField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["installation_id", "operation_id"], name="codverts_unique_reset_operation"),
        ]
        indexes = [models.Index(fields=["installation_id", "status", "created_epoch"])]
