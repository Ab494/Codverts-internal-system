"""The permission catalogue: every code a role can be granted, grouped by what people do on screen.

Old generic codes (systems.edit, technical.reveal ...) still exist as derived codes, so every
existing check keeps working while endpoints move to the specific codes.
"""

CATALOGUE = [
    ("clients", "Clients", [
        ("access", "Access Clients"), ("add_client", "Add Client"), ("edit_client", "Edit Client"),
        ("delete_client", "Delete Client"), ("add_contacts", "Add Contacts"),
        ("edit_contacts", "Edit Contacts"), ("add_notes", "Add Communication Notes"),
    ]),
    ("sales", "Sales", [
        ("access_quotations", "Access Quotations"), ("add_quotations", "Add Quotations"),
        ("edit_quotations", "Edit Quotations"), ("access_orders", "Access Sales Orders"),
        ("add_orders", "Add Sales Orders"), ("edit_orders", "Edit Sales Orders"),
        ("create_system", "Create System from Sales Order"),
    ]),
    ("finance", "Finance", [
        ("access_invoices", "Access Invoices"), ("create_invoice", "Create Invoice"),
        ("edit_invoice", "Edit Invoice"), ("delete_invoice", "Delete Invoice"),
        ("approve_invoice", "Approve Invoice"), ("cancel_invoice", "Cancel Invoice"),
        ("access_payments", "Access Payments"), ("record_payment", "Record Payment"),
        ("edit_payment", "Edit Payment"), ("delete_payment", "Delete Payment"),
    ]),
    ("systems", "Systems", [
        ("access", "Access Systems"), ("add_system", "Add System"), ("edit_details", "Edit System details"),
        ("delete_system", "Delete System"), ("edit_requirements", "Edit Requirements"),
        ("add_modules", "Add Modules"), ("edit_modules", "Edit Modules"),
        ("add_deployments", "Add Deployments"), ("edit_deployments", "Edit Deployments"),
        ("add_phases", "Add Phases"), ("edit_phases", "Edit Phases"), ("delete_phases", "Delete Phases"),
        ("assign_team", "Assign Team"), ("view_tasks", "View Tasks"), ("add_tasks", "Add Tasks"),
    ]),
    ("account_management", "Account Management", [
        ("access", "Access Account Management"),
        ("verify_accounts", "Verify Accounts"),
        ("manage_emails", "Manage Administrator Emails"),
        ("manage_connections", "Manage Connections"),
        ("rotate_password", "Change Password"),
        ("bulk_rotate", "Bulk Change Passwords"),
        ("approve_rotation", "Approve Password Changes"),
        ("view_history", "View Activity History"),
        ("view_vault", "Access Password Vault"),
        ("reveal_passwords", "Reveal Passwords"),
        ("manage_access", "Manage Account Access"),
    ]),
    ("technical", "Technical details", [
        ("access", "Access Technical details"), ("edit_record", "Edit Technical record"),
        ("add_access", "Add Access"), ("edit_access", "Edit Access"), ("delete_access", "Delete Access"),
        ("reveal_passwords", "Reveal Passwords"), ("hand_over_access", "Hand over Access"),
        ("download_docs", "Download Docs"),
    ]),
    ("handover", "Handover", [
        ("start", "Start Handover"), ("accept", "Accept Handover"), ("send_back", "Send Back Handover"),
    ]),
    ("tasks", "Tasks", [
        ("access", "Access Tasks"), ("add_task", "Add Tasks"), ("edit_task", "Edit Tasks"),
        ("update_own", "Update Own Task Status and Progress"), ("delete_task", "Delete Tasks"),
        ("add_comments", "Add Task Comments"),
    ]),
    ("meetings", "Meetings", [
        ("access", "Access Meetings (own and invited)"), ("view_all", "View All Meetings"),
        ("add_meeting", "Create Meetings"), ("edit_own", "Edit Own Meetings"),
        ("edit_all", "Edit All Meetings"), ("cancel_meeting", "Cancel Meetings"),
        ("delete_meeting", "Delete Meetings"), ("manage_attendees", "Manage Attendees"),
        ("record_minutes", "Record Meeting Minutes"), ("manage_actions", "Manage Action Items"),
        ("upload_documents", "Upload Meeting Documents"), ("view_reports", "View Meeting Reports"),
    ]),
    ("team", "Team", [
        ("access", "Access Team"), ("view_profiles", "View Team Profiles"),
        ("edit_profiles", "Edit Team Profiles"), ("view_assessments", "View Private Assessments"),
        ("add_assessments", "Add Assessments"),
    ]),
    ("organization", "Organization", [
        ("access_departments", "Access Departments"), ("add_departments", "Add Departments"),
        ("edit_departments", "Edit Departments"), ("manage_skills", "Manage Skills"),
    ]),
    ("administration", "Administration", [
        ("access_users", "Access Users"), ("add_users", "Add Users"), ("edit_users", "Edit Users"),
        ("toggle_users", "Activate / Deactivate Users"), ("access_roles", "Access Roles"),
        ("add_roles", "Add Roles"), ("edit_role_names", "Edit Role Names"),
        ("edit_role_permissions", "Edit Role Permissions"), ("delete_roles", "Delete Roles"),
        ("access_audit", "Access Audit Logs"),
    ]),
    ("people", "People", [
        ("access", "Open People"), ("view_records", "View Staff Records"),
        ("edit_records", "Edit Staff Records"), ("hire", "Hire and Add Staff"),
        ("manage_positions", "Manage Job Positions"), ("manage_leave_policy", "Manage Time Off Rules"),
        ("approve_time_off", "Review Time Off Without a Manager"),
        ("manage_attendance", "Manage Attendance"), ("import_attendance", "Import Attendance"),
        ("view_contracts", "View Contracts"), ("manage_contracts", "Manage Contracts"),
        ("view_documents", "View Staff Documents"), ("manage_documents", "Manage Staff Documents"),
        ("manage_recruitment", "Manage Recruitment"), ("manage_onboarding", "Manage Onboarding"),
        ("manage_offboarding", "Manage Offboarding"), ("view_reviews", "View Performance Reviews"),
        ("manage_reviews", "Manage Performance Reviews"), ("view_discipline", "View Disciplinary Records"),
        ("manage_discipline", "Manage Disciplinary Records"),
        ("view_sensitive_ids", "View ID, KRA, NSSF and SHA Numbers"),
        ("view_personal_details", "View Date of Birth and Emergency Contact"),
        ("manage_personal_details", "Edit Date of Birth and Emergency Contact"),
        ("view_next_of_kin", "View Next of Kin"),
        ("manage_next_of_kin", "Manage Next of Kin"),
        ("submit_employment_changes", "Submit Employment Change Requests"),
        ("approve_employment_changes", "Decide Assigned Employment Change Requests"),
        ("view_employment_requests", "View Employment Change Requests"),
        ("manage_approval_flows", "Manage Approval Flows"),
    ]),
    ("payroll", "Payroll", [
        ("access", "Open Payroll"), ("view_salaries", "View Salaries"),
        ("edit_compensation", "Edit Pay and Compensation"),
        ("manage_items", "Manage Allowances and Deductions"), ("manage_loans", "Manage Loans and Advances"),
        ("run_payroll", "Prepare Payroll"), ("approve_payroll", "Approve Payroll"),
        ("mark_paid", "Record Payments"), ("view_all_payslips", "View All Payslips"),
        ("manage_statutory_rules", "Manage Tax and Statutory Rules"), ("view_reports", "View Payroll Reports"),
    ]),
]

_CRUD = ["view", "create", "edit", "delete"]
# The old generic actions per module. Still used to decide which action a request method needs.
MODULE_ACTIONS = {
    "clients": _CRUD,
    "sales": _CRUD,
    "projects": _CRUD,
    "systems": _CRUD,
    "finance": _CRUD,
    "tasks": _CRUD,
    "meetings": _CRUD,
    "technical": ["view", "edit", "reveal", "handover"],
    "team": ["view", "edit"],
    "organization": ["view", "edit"],
    "administration": ["view", "edit"],
    "people": ["view", "edit"],
    "payroll": ["view", "edit"],
}
LEGACY_CODES = [f"{m}.{a}" for m, acts in MODULE_ACTIONS.items() for a in acts]

# Protected personnel information and delegated approvals require an explicit grant.
# Full-access roles do not inherit these codes.
SENSITIVE_CODES = frozenset(
    [f"payroll.{a}" for m, _, acts in CATALOGUE if m == "payroll" for a, _ in acts]
    + ["payroll.view", "payroll.edit"]
    + [f"account_management.{a}" for m, _, acts in CATALOGUE
       if m == "account_management" for a, _ in acts]
    + [f"people.{a}" for a in (
        "view_sensitive_ids", "view_contracts", "manage_contracts", "view_documents",
        "view_personal_details", "manage_personal_details",
        "view_next_of_kin", "manage_next_of_kin",
        "submit_employment_changes", "approve_employment_changes", "view_employment_requests",
        "manage_documents", "view_discipline", "manage_discipline", "approve_time_off",
    )]
)

# An old generic code is true when the user holds ANY of these new codes.
DERIVE = {
    "clients.view": ["clients.access"],
    "clients.create": ["clients.add_client", "clients.add_contacts", "clients.add_notes"],
    "clients.edit": ["clients.edit_client", "clients.edit_contacts"],
    "clients.delete": ["clients.delete_client"],
    "sales.view": ["sales.access_quotations", "sales.access_orders"],
    "sales.create": ["sales.add_quotations", "sales.add_orders", "sales.create_system"],
    "sales.edit": ["sales.edit_quotations", "sales.edit_orders"],
    "sales.delete": ["sales.edit_quotations", "sales.edit_orders"],
    "finance.view": ["finance.access_invoices", "finance.access_payments"],
    "finance.create": ["finance.create_invoice", "finance.record_payment"],
    "finance.edit": ["finance.edit_invoice", "finance.edit_payment"],
    "finance.delete": ["finance.delete_invoice", "finance.delete_payment"],
    "projects.view": ["systems.access"],
    "projects.create": ["systems.add_system", "systems.add_phases"],
    "projects.edit": ["systems.edit_details", "systems.edit_requirements", "systems.edit_phases", "systems.assign_team"],
    "projects.delete": ["systems.delete_system", "systems.delete_phases"],
    "systems.view": ["systems.access"],
    "systems.create": ["systems.add_modules", "systems.add_deployments"],
    "systems.edit": ["systems.edit_modules", "systems.edit_deployments"],
    "systems.delete": ["systems.edit_modules", "systems.edit_deployments"],
    "tasks.view": ["tasks.access"],
    "tasks.create": ["tasks.add_task"],
    "tasks.edit": ["tasks.edit_task"],
    "tasks.delete": ["tasks.delete_task"],
    "meetings.view": ["meetings.access"],
    "meetings.create": ["meetings.add_meeting"],
    "meetings.edit": ["meetings.edit_own", "meetings.edit_all"],
    "meetings.delete": ["meetings.delete_meeting"],
    "technical.view": ["technical.access"],
    "technical.edit": ["technical.edit_record", "technical.add_access", "technical.edit_access", "technical.delete_access"],
    "technical.reveal": ["technical.reveal_passwords"],
    "technical.handover": ["technical.hand_over_access"],
    "team.view": ["team.access"],
    "team.edit": ["team.edit_profiles"],
    "organization.view": ["organization.access_departments"],
    "organization.edit": ["organization.add_departments", "organization.edit_departments", "organization.manage_skills"],
    "administration.view": ["administration.access_users", "administration.access_roles", "administration.access_audit"],
    "administration.edit": [
        "administration.add_users", "administration.edit_users", "administration.toggle_users",
        "administration.add_roles", "administration.edit_role_names",
        "administration.edit_role_permissions", "administration.delete_roles",
    ],
    "people.view": ["people.access"],
    "people.edit": [
        "people.edit_records", "people.hire", "people.manage_positions", "people.manage_leave_policy",
        "people.manage_attendance", "people.import_attendance", "people.manage_contracts",
        "people.manage_documents", "people.manage_recruitment", "people.manage_onboarding",
        "people.manage_offboarding", "people.manage_reviews", "people.manage_discipline",
        "people.manage_approval_flows",
    ],
    "payroll.view": ["payroll.access"],
    "payroll.edit": [
        "payroll.edit_compensation", "payroll.manage_items", "payroll.manage_loans",
        "payroll.run_payroll", "payroll.approve_payroll", "payroll.mark_paid",
        "payroll.manage_statutory_rules",
    ],
}

# New codes a role also receives when it is converted from the old codes (never derived back).
EXTRA_FORWARD = {
    "technical.view": ["technical.download_docs", "handover.accept", "handover.send_back"],
    "technical.edit": ["handover.start"],
    "tasks.view": ["tasks.update_own", "tasks.add_comments", "systems.view_tasks"],
    "tasks.create": ["systems.add_tasks"],
    "meetings.edit": [
        "meetings.view_all", "meetings.cancel_meeting", "meetings.manage_attendees",
        "meetings.record_minutes", "meetings.manage_actions", "meetings.upload_documents",
        "meetings.view_reports",
    ],
    "people.view": ["people.view_records", "people.view_reviews"],
    "team.view": ["team.view_profiles"],
    "team.edit": ["team.view_assessments", "team.add_assessments"],
    "finance.edit": ["finance.approve_invoice", "finance.cancel_invoice"],
}

FORWARD = {old: DERIVE[old] + EXTRA_FORWARD.get(old, []) for old in DERIVE}


def all_codes():
    return [f"{module}.{action}" for module, _, actions in CATALOGUE for action, _ in actions]


def derive_legacy(codes):
    codes = set(codes)
    return {old for old, new in DERIVE.items() if codes & set(new)}
