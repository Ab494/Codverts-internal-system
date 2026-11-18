from django.db import migrations

MEETING_CODES = [
    "meetings.access", "meetings.view_all", "meetings.add_meeting", "meetings.edit_own",
    "meetings.edit_all", "meetings.cancel_meeting", "meetings.delete_meeting",
    "meetings.manage_attendees", "meetings.record_minutes", "meetings.manage_actions",
    "meetings.upload_documents", "meetings.view_reports",
]
PM_CODES = MEETING_CODES
FULL_ACCESS = ("super-admin", "administrator")


def forward(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    Grant = apps.get_model("accounts", "RolePermission")
    for role in Role.objects.all():
        held = set(Grant.objects.filter(role=role).values_list("code", flat=True))
        if role.slug in FULL_ACCESS:
            wanted = MEETING_CODES
        elif role.slug == "project-manager":
            wanted = PM_CODES
        elif held & {"team.access", "tasks.access"}:
            wanted = ["meetings.access"]
        else:
            continue
        for code in wanted:
            Grant.objects.get_or_create(role=role, code=code)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0005_new_permission_codes"),
    ]

    operations = [
        migrations.RunPython(forward, migrations.RunPython.noop),
    ]
