import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("hr", "0024_employment_applications"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PositionCapacity",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("version", models.PositiveIntegerField()),
                ("authorized_headcount", models.PositiveIntegerField(blank=True, null=True)),
                ("reason", models.CharField(max_length=500)),
                ("recorded_at", models.DateTimeField(auto_now_add=True)),
                ("position", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name="capacity_revisions", to="hr.position",
                )),
                ("recorded_by", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                "ordering": ["-version"],
                "constraints": [
                    models.UniqueConstraint(fields=("position", "version"), name="hr_capacity_position_version"),
                    models.CheckConstraint(condition=models.Q(version__gte=1), name="hr_capacity_positive_version"),
                    models.CheckConstraint(condition=~models.Q(reason=""), name="hr_capacity_reason_required"),
                ],
            },
        ),
    ]
