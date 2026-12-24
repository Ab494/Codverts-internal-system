from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("hr", "0026_employment_role_routing")]
    operations = [
        migrations.AlterField(
            model_name="employmentsubmission", name="route",
            field=models.ForeignKey("hr.employmentapprovalroute", null=True, on_delete=models.PROTECT, related_name="+"),
        ),
        migrations.AddField(
            model_name="employmentdecision", name="permission_review",
            field=models.BooleanField(default=False, db_default=False),
        ),
    ]
