from django.db import migrations

CODES = [
    "sales.access_leads", "sales.add_leads", "sales.edit_leads", "sales.delete_leads",
    "sales.access_opportunities", "sales.add_opportunities", "sales.edit_opportunities",
]


def forward(apps, schema_editor):
    apps.get_model("accounts", "RolePermission").objects.filter(code__in=CODES).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0006_meetings_permissions"),
    ]

    operations = [
        migrations.RunPython(forward, migrations.RunPython.noop),
    ]
