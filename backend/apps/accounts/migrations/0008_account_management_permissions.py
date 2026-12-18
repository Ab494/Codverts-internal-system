from django.db import migrations


ADMIN_ROLES = ("super-admin", "administrator")

ACCOUNT_MANAGEMENT_CODES = (
    "account_management.access",
    "account_management.verify_accounts",
    "account_management.manage_emails",
    "account_management.manage_connections",
    "account_management.rotate_password",
    "account_management.bulk_rotate",
    "account_management.approve_rotation",
    "account_management.view_history",
    "account_management.view_vault",
    "account_management.reveal_passwords",
    "account_management.manage_access",
)


def forward(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    RolePermission = apps.get_model("accounts", "RolePermission")
    db_alias = schema_editor.connection.alias

    roles = Role.objects.using(db_alias).filter(
        slug__in=ADMIN_ROLES,
        is_system=True,
    )

    RolePermission.objects.using(db_alias).bulk_create(
        [
            RolePermission(role_id=role.pk, code=code)
            for role in roles
            for code in ACCOUNT_MANAGEMENT_CODES
        ],
        ignore_conflicts=True,
    )


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0007_drop_leads_opportunities_codes"),
    ]

    operations = [
        migrations.RunPython(
            forward,
            migrations.RunPython.noop,
        ),
    ]
