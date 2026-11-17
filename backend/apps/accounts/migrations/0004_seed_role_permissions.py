from django.db import migrations

FULL = {"super-admin", "administrator"}

ACTIONS = {
    "clients": ["view", "create", "edit", "delete"],
    "sales": ["view", "create", "edit", "delete"],
    "projects": ["view", "create", "edit", "delete"],
    "systems": ["view", "create", "edit", "delete"],
    "finance": ["view", "create", "edit", "delete"],
    "tasks": ["view", "create", "edit", "delete"],
    "technical": ["view", "edit", "reveal", "handover"],
    "team": ["view", "edit"],
    "organization": ["view", "edit"],
    "administration": ["view", "edit"],
}

# Snapshot of MODULE_ACCESS at the time of this migration.
ACCESS = {
    "clients": {"read": {"sales", "project-manager", "finance", "support", "developer"}, "write": {"sales", "project-manager"}},
    "sales": {"read": {"sales", "project-manager", "finance"}, "write": {"sales"}},
    "projects": {"read": {"project-manager", "developer", "sales", "finance", "technicaldevops", "support"}, "write": {"project-manager"}},
    "finance": {"read": {"finance", "project-manager"}, "write": {"finance"}},
    "tasks": {"read": {"project-manager", "developer", "technicaldevops"}, "write": {"project-manager", "technicaldevops"}},
    "technical": {"read": {"project-manager", "developer", "technicaldevops"}, "write": {"project-manager", "technicaldevops"}},
    "systems": {"read": {"project-manager", "developer", "sales", "finance", "technicaldevops", "support"}, "write": {"project-manager", "technicaldevops"}},
    "administration": {"read": set(), "write": set()},
    "organization": {"read": {"hr"}, "write": {"hr"}},
    "team": {"read": {"finance", "hr", "sales", "project-manager", "developer", "support", "technicaldevops", "employee"}, "write": {"hr"}},
}


def forward(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    Grant = apps.get_model("accounts", "RolePermission")
    for role in Role.objects.all():
        codes = set()
        if role.slug in FULL:
            codes = {f"{m}.{a}" for m, acts in ACTIONS.items() for a in acts}
        else:
            for module, acts in ACTIONS.items():
                rule = ACCESS[module]
                if role.slug in rule["read"] | rule["write"]:
                    codes.add(f"{module}.view")
                if role.slug in rule["write"]:
                    codes |= {f"{module}.{a}" for a in acts if a != "view"}
        for code in codes:
            Grant.objects.get_or_create(role=role, code=code)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0003_role_permissions"),
    ]

    operations = [
        migrations.RunPython(forward, migrations.RunPython.noop),
    ]
