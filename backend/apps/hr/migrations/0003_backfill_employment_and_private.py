import hashlib
import hmac
import os

from django.conf import settings
from django.db import migrations
from django.utils import timezone

from apps.projects.vault import SecretsUnavailable, encrypt


def backfill(apps, schema_editor):
    db = schema_editor.connection.alias
    Profile = apps.get_model("organization", "EmployeeProfile")
    records = apps.get_model("hr", "EmploymentRecord").objects.using(db)
    private_details = apps.get_model("hr", "EmployeePrivate").objects.using(db)

    for profile in Profile.objects.using(db).order_by("pk").iterator():
        effective_from = profile.date_hired
        if effective_from is None:
            created_at = profile.created_at
            effective_from = (
                timezone.localdate(created_at) if timezone.is_aware(created_at) else created_at.date()
            )
        records.create(
            employee_id=profile.pk,
            effective_from=effective_from,
            department_id=profile.department_id,
            supervisor_id=profile.supervisor_id,
            employment_type=profile.employment_type,
            status=profile.employment_status,
            reason="hired",
        )

        value = profile.national_id.strip()
        if not value:
            continue
        master_key = getattr(settings, "SECRETS_ENCRYPTION_KEY", "") or os.environ.get(
            "SECRETS_ENCRYPTION_KEY", ""
        )
        if not master_key:
            raise RuntimeError("SECRETS_ENCRYPTION_KEY is required to backfill national IDs.")
        try:
            encrypted = encrypt(value)
        except SecretsUnavailable as exc:
            raise RuntimeError("A valid SECRETS_ENCRYPTION_KEY is required to backfill national IDs.") from exc

        # Keep this compatible with the blind index introduced alongside hr.0002.
        normalized = "".join(value.split()).upper()
        key_bytes = master_key.encode() if isinstance(master_key, str) else master_key
        key = hashlib.sha256(b"hr-blind-index:" + key_bytes).digest()
        digest = hmac.new(key, normalized.encode(), hashlib.sha256).hexdigest()

        if private_details.filter(national_id_hash=digest).exclude(employee_id=profile.pk).exists():
            raise RuntimeError("Duplicate national IDs must be resolved before applying the HR backfill.")
        private, _ = private_details.get_or_create(employee_id=profile.pk)
        if private.national_id_enc:
            if private.national_id_hash != digest:
                raise RuntimeError("Existing protected national ID conflicts with the HR backfill.")
            continue
        private.national_id_enc = encrypted
        private.national_id_last4 = normalized[-4:]
        private.national_id_hash = digest
        private.save(update_fields=["national_id_enc", "national_id_last4", "national_id_hash", "updated_at"])


class Migration(migrations.Migration):
    dependencies = [
        ("hr", "0002_employment_and_private"),
    ]

    operations = [
        migrations.RunPython(backfill),
    ]
