import os

import django.db.models.deletion
from django.db import migrations, models


def refuse_to_delete_pipeline_data(apps, schema_editor):
    """Migration 0005 deletes leads and opportunities, so never do that silently to real data."""
    Lead = apps.get_model("sales", "Lead")
    Opportunity = apps.get_model("sales", "Opportunity")
    leads, opportunities = Lead.objects.count(), Opportunity.objects.count()
    if (leads or opportunities) and os.environ.get("ALLOW_DELETE_LEADS_OPPORTUNITIES") != "1":
        raise RuntimeError(
            f"This database has {leads} lead(s) and {opportunities} opportunity(ies), which this migration "
            "series deletes. Export them first (Django admin), then run migrate again with "
            "ALLOW_DELETE_LEADS_OPPORTUNITIES=1."
        )


def copy_client_from_opportunity(apps, schema_editor):
    Quotation = apps.get_model("sales", "Quotation")
    for quotation in Quotation.objects.select_related("opportunity"):
        quotation.client_id = quotation.opportunity.client_id
        quotation.save(update_fields=["client"])


class Migration(migrations.Migration):

    dependencies = [
        ("sales", "0003_alter_salesorder_quotation"),
    ]

    operations = [
        migrations.RunPython(refuse_to_delete_pipeline_data, migrations.RunPython.noop),
        migrations.AddField(
            model_name="quotation",
            name="client",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="quotations",
                to="clients.client",
            ),
        ),
        migrations.RunPython(copy_client_from_opportunity, migrations.RunPython.noop),
    ]
