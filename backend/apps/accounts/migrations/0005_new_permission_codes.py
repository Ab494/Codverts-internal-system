from django.db import migrations

# Snapshot: old generic code -> new specific codes.
FORWARD = {'administration.edit': ['administration.add_roles',
                         'administration.add_users',
                         'administration.delete_roles',
                         'administration.edit_role_names',
                         'administration.edit_role_permissions',
                         'administration.edit_users',
                         'administration.toggle_users'],
 'administration.view': ['administration.access_audit',
                         'administration.access_roles',
                         'administration.access_users'],
 'clients.create': ['clients.add_client', 'clients.add_contacts', 'clients.add_notes'],
 'clients.delete': ['clients.delete_client'],
 'clients.edit': ['clients.edit_client', 'clients.edit_contacts'],
 'clients.view': ['clients.access'],
 'finance.create': ['finance.create_invoice', 'finance.record_payment'],
 'finance.delete': ['finance.delete_invoice', 'finance.delete_payment'],
 'finance.edit': ['finance.edit_invoice', 'finance.edit_payment'],
 'finance.view': ['finance.access_invoices', 'finance.access_payments'],
 'organization.edit': ['organization.add_departments',
                       'organization.edit_departments',
                       'organization.manage_skills'],
 'organization.view': ['organization.access_departments'],
 'projects.create': ['systems.add_phases', 'systems.add_system'],
 'projects.delete': ['systems.delete_phases', 'systems.delete_system'],
 'projects.edit': ['systems.assign_team',
                   'systems.edit_details',
                   'systems.edit_phases',
                   'systems.edit_requirements'],
 'projects.view': ['systems.access'],
 'sales.create': ['sales.add_leads',
                  'sales.add_opportunities',
                  'sales.add_orders',
                  'sales.add_quotations',
                  'sales.create_system'],
 'sales.delete': ['sales.delete_leads'],
 'sales.edit': ['sales.edit_leads', 'sales.edit_opportunities', 'sales.edit_orders', 'sales.edit_quotations'],
 'sales.view': ['sales.access_leads',
                'sales.access_opportunities',
                'sales.access_orders',
                'sales.access_quotations'],
 'systems.create': ['systems.add_deployments', 'systems.add_modules'],
 'systems.delete': ['systems.edit_deployments', 'systems.edit_modules'],
 'systems.edit': ['systems.edit_deployments', 'systems.edit_modules'],
 'systems.view': ['systems.access'],
 'tasks.create': ['systems.add_tasks', 'tasks.add_task'],
 'tasks.delete': ['tasks.delete_task'],
 'tasks.edit': ['tasks.edit_task'],
 'tasks.view': ['systems.view_tasks', 'tasks.access', 'tasks.add_comments', 'tasks.update_own'],
 'team.edit': ['team.add_assessments', 'team.edit_profiles', 'team.view_assessments'],
 'team.view': ['team.access', 'team.view_profiles'],
 'technical.edit': ['handover.start',
                    'technical.add_access',
                    'technical.delete_access',
                    'technical.edit_access',
                    'technical.edit_record'],
 'technical.handover': ['technical.hand_over_access'],
 'technical.reveal': ['technical.reveal_passwords'],
 'technical.view': ['handover.accept', 'handover.send_back', 'technical.access', 'technical.download_docs']}


def forward(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    Grant = apps.get_model("accounts", "RolePermission")
    for role in Role.objects.all():
        old = set(Grant.objects.filter(role=role, code__in=list(FORWARD)).values_list("code", flat=True))
        if not old:
            continue
        new = set()
        for code in old:
            new |= set(FORWARD[code])
        Grant.objects.filter(role=role, code__in=old).delete()
        for code in new:
            Grant.objects.get_or_create(role=role, code=code)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0004_seed_role_permissions"),
    ]

    operations = [
        migrations.RunPython(forward, migrations.RunPython.noop),
    ]
