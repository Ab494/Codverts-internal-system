import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("sales", "0004_quotation_client"),
    ]

    operations = [
        migrations.AlterField(
            model_name="quotation",
            name="client",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="quotations",
                to="clients.client",
            ),
        ),
        migrations.RemoveField(model_name="quotation", name="opportunity"),
        migrations.DeleteModel(name="Lead"),
        migrations.DeleteModel(name="Opportunity"),
    ]
