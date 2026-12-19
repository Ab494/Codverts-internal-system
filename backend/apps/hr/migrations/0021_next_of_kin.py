import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("hr", "0020_offboarding_template_updated"),
        ("organization", "0003_people_fields"),
    ]

    operations = [
        migrations.CreateModel(
            name="NextOfKin",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("full_name", models.CharField(max_length=120)),
                ("relationship", models.CharField(max_length=80)),
                ("phone", models.CharField(max_length=30)),
                ("alternative_phone", models.CharField(blank=True, max_length=30)),
                ("email", models.EmailField(blank=True, max_length=254)),
                ("address", models.CharField(blank=True, max_length=300)),
                ("is_primary", models.BooleanField(default=False)),
                ("employee", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE, related_name="next_of_kin",
                    to="organization.employeeprofile",
                )),
            ],
            options={
                "ordering": ["-is_primary", "pk"],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(is_primary=True), fields=("employee",), name="hr_one_primary_kin",
                    ),
                ],
            },
        ),
    ]
