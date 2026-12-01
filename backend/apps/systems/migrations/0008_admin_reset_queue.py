from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("systems", "0007_admin_reset_dispatch")]

    operations = [
        migrations.AddField(
            model_name="adminresetdispatch", name="next_attempt_at",
            field=models.DateTimeField(db_index=True, null=True),
        ),
        migrations.AddField(
            model_name="adminresetdispatch", name="lease_token", field=models.UUIDField(null=True),
        ),
    ]
