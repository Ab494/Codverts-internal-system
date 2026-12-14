from django.db import migrations


def seed_administrator_email(apps, schema_editor):
    AdministratorEmail = apps.get_model(
        "systems", "ManagedAdministratorEmail"
    )

    AdministratorEmail.objects.using(
        schema_editor.connection.alias
    ).get_or_create(
        email="codverts@gmail.com",
        defaults={
            "label": "Shared administrator",
            "is_active": True,
            "is_default": True,
        },
    )


class Migration(migrations.Migration):

    dependencies = [
        ("systems", "0019_managed_administrator_email"),
    ]

    operations = [
        migrations.RunPython(
            seed_administrator_email,
            migrations.RunPython.noop,
        ),
    ]
