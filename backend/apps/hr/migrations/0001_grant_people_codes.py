from django.db import migrations

# A frozen snapshot of the codes this migration grants. It does not import the live
# catalogue, so later catalogue changes cannot alter what this migration did.
OPEN_PEOPLE = [
    "people.access", "people.view_records", "people.edit_records", "people.hire",
    "people.manage_positions", "people.manage_leave_policy", "people.manage_attendance",
    "people.import_attendance", "people.manage_recruitment", "people.manage_onboarding",
    "people.manage_offboarding", "people.view_reviews", "people.manage_reviews",
    "people.manage_approval_flows",
]
SENSITIVE_PEOPLE = [
    "people.view_sensitive_ids", "people.view_contracts", "people.manage_contracts",
    "people.view_documents", "people.manage_documents", "people.view_discipline",
    "people.manage_discipline",
]
GRANTS = {
    # Full-access roles get every People code except the sensitive ones (plan decision D1).
    "administrator": OPEN_PEOPLE,
    "super-admin": OPEN_PEOPLE,
    # HR gets every People code. Nobody gets a Payroll code by default.
    "hr": OPEN_PEOPLE + SENSITIVE_PEOPLE,
}


def grant(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    RolePermission = apps.get_model("accounts", "RolePermission")
    for slug, codes in GRANTS.items():
        role = Role.objects.filter(slug=slug).first()
        if role is None:
            continue
        for code in codes:
            RolePermission.objects.get_or_create(role=role, code=code)


def revoke(apps, schema_editor):
    RolePermission = apps.get_model("accounts", "RolePermission")
    for slug, codes in GRANTS.items():
        RolePermission.objects.filter(role__slug=slug, code__in=codes).delete()


class Migration(migrations.Migration):
    dependencies = [("accounts", "0007_drop_leads_opportunities_codes")]
    operations = [migrations.RunPython(grant, revoke)]
