from django.db import migrations
from django.utils.text import slugify

ROLES = [
    ("Super Admin", "Full access, manages system settings and admins."),
    ("Administrator", "Manages users, roles, and departments."),
    ("Finance", "Handles invoices, payments, and expenses."),
    ("HR", "Manages employee records, leave, and payroll."),
    ("Sales", "Manages clients, leads, and quotations."),
    ("Project Manager", "Manages projects, tasks, and milestones."),
    ("Developer", "Assigned to projects and tasks."),
    ("Support", "Handles tickets and client issue history."),
    ("Technical/DevOps", "Manages servers, domains, and deployments."),
    ("Employee", "Access to own profile, tasks, and leave."),
]


def seed_roles(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    for name, description in ROLES:
        Role.objects.get_or_create(
            name=name,
            defaults={
                "slug": slugify(name),
                "description": description,
                "is_system": True,
            },
        )


def remove_seeded_roles(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    Role.objects.filter(name__in=[name for name, _ in ROLES], is_system=True).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_roles, remove_seeded_roles),
    ]
