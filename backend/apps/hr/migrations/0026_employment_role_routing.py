from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("hr", "0025_position_capacity"),
        ("accounts", "0001_initial"),
    ]
    operations = [
        migrations.AddField(
            model_name="employmentapprovalroute", name="role",
            field=models.ForeignKey("accounts.role", null=True, on_delete=models.PROTECT, related_name="+"),
        ),
        migrations.AlterField(
            model_name="employmentapprovalroute", name="primary",
            field=models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+"),
        ),
        migrations.AlterField(
            model_name="employmentsubmission", name="approver",
            field=models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+"),
        ),
        migrations.AddField(
            model_name="employmentdecision", name="admin_override",
            field=models.BooleanField(default=False, db_default=False),
        ),
        migrations.AddConstraint(
            model_name="employmentapprovalroute",
            constraint=models.CheckConstraint(
                condition=models.Q(role__isnull=True, primary__isnull=False) |
                models.Q(role__isnull=False, primary__isnull=True, alternate__isnull=True),
                name="hr_route_one_target",
            ),
        ),
        migrations.AddConstraint(
            model_name="employmentdecision",
            constraint=models.CheckConstraint(
                condition=models.Q(admin_override=False) | (~models.Q(comment="") & ~models.Q(outcome="withdrawn")),
                name="hr_override_requires_reason",
            ),
        ),
    ]
