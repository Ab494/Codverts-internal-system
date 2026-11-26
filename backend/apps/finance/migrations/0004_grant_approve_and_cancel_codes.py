from django.db import migrations

NEW = ["finance.approve_invoice", "finance.cancel_invoice"]


def forward(apps, schema_editor):
    """Keep today's behaviour: every role that can edit invoices also gets the new approve and cancel rights."""
    RolePermission = apps.get_model("accounts", "RolePermission")
    holders = list(RolePermission.objects.filter(code="finance.edit_invoice").values_list("role_id", flat=True))
    for role_id in holders:
        for code in NEW:
            RolePermission.objects.get_or_create(role_id=role_id, code=code)


class Migration(migrations.Migration):

    dependencies = [
        ("finance", "0003_renewal_plans"),
        ("accounts", "0007_drop_leads_opportunities_codes"),
    ]

    operations = [
        migrations.RunPython(forward, migrations.RunPython.noop),
    ]
