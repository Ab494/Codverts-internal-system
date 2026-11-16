from django.db import migrations


def forward(apps, schema_editor):
    Technical = apps.get_model("projects", "ProjectTechnicalRecord")
    Access = apps.get_model("projects", "ProjectAccess")
    for t in Technical.objects.all():
        rows = []
        if t.domain_name:
            rows.append(dict(access_type="domain", label="Domain", host=t.domain_name))
        if t.application_url:
            rows.append(dict(access_type="application", label="Production site", url=t.application_url))
        if t.staging_url:
            rows.append(dict(access_type="staging", label="Staging site", url=t.staging_url))
        if t.hosting_provider or t.server_name or t.server_ip:
            lines = []
            if t.hosting_provider:
                lines.append(f"Provider: {t.hosting_provider}")
            if t.server_name:
                lines.append(f"Server name: {t.server_name}")
            rows.append(dict(
                access_type="ssh", label="Server",
                host=str(t.server_ip) if t.server_ip else t.server_name,
                notes="\n".join(lines),
            ))
        if t.hosting_panel:
            rows.append(dict(access_type="hosting_panel", label=t.hosting_panel))
        if t.database:
            rows.append(dict(access_type="database", label="Database", notes=f"Database name: {t.database}"))
        if t.technology_stack or t.deployment_method or t.documentation or t.documentation_url:
            lines = []
            if t.technology_stack:
                lines.append(f"Stack: {t.technology_stack}")
            if t.deployment_method:
                lines.append(f"Deployment method: {t.deployment_method}")
            if t.documentation:
                lines.append(t.documentation)
            rows.append(dict(
                access_type="deployment", label="Deployment & docs",
                url=t.documentation_url, notes="\n".join(lines),
            ))
        if rows and t.credentials_reference:
            rows[0]["credentials_reference"] = t.credentials_reference
        for row in rows:
            if Access.objects.filter(project_id=t.project_id, label=row["label"]).exists():
                continue
            Access.objects.create(project_id=t.project_id, updated_by_id=t.updated_by_id, **row)


class Migration(migrations.Migration):

    dependencies = [
        ("projects", "0012_access_host_and_types"),
    ]

    operations = [
        migrations.RunPython(forward, migrations.RunPython.noop),
    ]
