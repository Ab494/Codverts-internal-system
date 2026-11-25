# People and Payroll: design plan (Phase 0)

Status: decisions D1 to D8 recorded 2026-11-25; waiting for final approval to start Phase 1. Branch: feature/people-payroll.
Nothing in this plan has been built. No migrations have been run.

## 1. Goal and the end-user rule

Build People and Payroll inside Codverts Ops: HR Management, Payroll Management and Employee Self-Service on ONE shared employee record.

The hard requirement is the end-user rule. Most users are non-technical and must work without training:
- Plain words ("Time off", "Take-home pay"), one obvious main action per screen, any common task in 3 clicks or fewer.
- Multi-step jobs are wizards with a progress bar: hire, run payroll, request time off, offboard.
- Every empty page says what it is for and offers the one button that fills it.
- Plain statuses with colour and words, using the shared StatusBadge.
- Every calculated number is clickable and shows "how this was worked out" in plain steps.
- Errors say what to do next. Confirmations name the person and the action.
- Role-simplified navigation. Phone first for self-service.
- Acceptance test for every screen: someone who has never seen it completes the main task alone on the first try.
- A real user tries each finished phase before we call it done.

## 2. Decisions already made

- 5 to 10 staff, paid monthly, by bank transfer.
- Approvers are Steve and HR.
- Attendance can be imported (Connecteam Time Clock export) AND entered here. Each record carries a source, so Connecteam can be dropped later without a rewrite.
- Payslips reuse the company name, logo, offices and KRA PIN already used on the invoice print page.
- No existing employee data to import yet. Staff are entered through the hire wizard.
- One database (codverts_ops). Until this branch merges: additive migrations only (new tables, new nullable columns), backup before every migrate, and migrate --plan first.
- Every employee has a User account (they need one for self-service).

## 3. What exists and is reused

- accounts: User, Role, RolePermission, catalogue.py (CATALOGUE, DERIVE, EXTRA_FORWARD), permissions.py (MODULE_ACCESS, has_code, ModuleRolePermission with action_codes), MeView returning modules and permissions. Role slugs "hr" and "employee" already exist.
- organization: Department, EmployeeProfile (one-to-one with User, supervisor, employment type and status, hire and end dates), Skill, Assessment, Team directory API and pages, access.py (can_see_private).
- audit: AuditLog and signals.py (TRACKED_MODELS).
- projects/vault.py: Fernet encrypt and decrypt using SECRETS_ENCRYPTION_KEY.
- Frontend: useCan, Can, StatusBadge, Badge, Button, Modal, Field, StatTile, EmptyState, DataTable, Toast, formatMoney, formatDate, firstError, the users register page layout, lib/company.ts (COMPANY) and the invoice print page.
- Postgres container codverts_ops_db on port 5435 (running and healthy).

## 4. Gaps and problems found in the inspection

1. audit/signals.py masks only "password" and "national_id". Every other changed field is written to the log in plain text. Tracking a salary or bank model as-is would copy amounts into the audit log. A per-model sensitive-field mask is needed BEFORE any HR or Payroll model is tracked. There are also no "viewed" events.
2. EmployeeProfile.national_id is plain text.
3. Nothing is effective-dated. Department, supervisor, title, type and status are single current values.
4. The sidebar is a flat NAV_ITEMS list driven by me.modules. There is no "My space" or "My team".
5. The only notification model is MeetingNotification, which is meeting specific.
6. FULL_ACCESS_ROLES (super-admin, administrator) hold every code, so they would see salaries (see decision D1).
7. StatusBadge shows the raw key as the label ("in_progress") and has no "approved" tone. Plain labels need an override map.
8. Company details live only in the frontend (lib/company.ts), so payslips are rendered by the frontend like invoices.
9. The worktree has no frontend/node_modules and no backend venv (the main repo's venv will be used).
10. The main repo holds uncommitted work from another lane on hot files: finance codes in accounts/catalogue.py and a label change in dashboard-shell.tsx. I will not edit those files until that work is committed and pulled.

## 5. Architecture

- New Django apps: hr, payroll. Migrations in organization are owned by this lane from now on.
- organization changes are additive only. No cross-app foreign key from organization to hr (this avoids circular migrations). Current position is derived from EmploymentRecord; EmployeeProfile.job_title stays as a cached text copy.
- HR is the source of truth for people facts. Payroll never reads the cached profile fields. It calls one service, hr.services.employment_as_of(employee, date), and payroll's own records as of a date.
- Approved HR changes flow to Payroll through effective dates: EmploymentRecord and Compensation rows have effective_from, and the payroll run reads them as of the pay period.
- A pure-Python statutory engine (no database inside the functions) takes rule data in and returns a line with explanation steps. This makes it easy to test with worked examples.
- API under /api/v1/ with prefixes people/, payroll/ and me/ (self-service). Self-service endpoints always filter to the signed-in employee. They never take an employee id from the client.

## 6. Data model

Money is DecimalField(max_digits=12, decimal_places=2). Rounding rules are stored with the statutory rules.

organization (additive):
- Department.parent (self FK, null).
- EmployeeProfile: date_of_birth, emergency_contact_name, emergency_contact_phone, probation_ends_on (all nullable). The old national_id column stays until after merge.

hr:
- Position(title, department, description, is_active).
- EmploymentRecord(employee, effective_from, department, position, supervisor, employment_type, status, reason, note, approval, created_by, applied_at). History is never edited; a correction adds a new row. A service applies due rows to the cached profile fields (on approval and by a daily command).
- EmployeePrivate(employee one-to-one): national_id, KRA PIN, NSSF number, SHA number, bank name, bank branch, account name, account number. Identifiers and account number are encrypted with the vault; last 4 digits are stored for masked display.
- LeaveType, LeavePolicy (effective-dated: days per year, accrual style, carry-over limit, who it applies to), LeaveRequest, LeaveLedgerEntry (every balance change as a +/- row, so "how this balance was worked out" is just the list of rows), PublicHoliday (editable data).
- AttendanceRecord(employee, date, clock_in, clock_out, source = connecteam_import | entered | self, note, import batch) and AttendanceImport (CSV upload with a column-mapping step).
- Contract(employee, kind, start, end, status, document) and EmployeeDocument(employee, category, title, private file, expires_on, visible_to_employee).
- Vacancy, Applicant (stages and notes), OnboardingChecklist and OffboardingChecklist (templates plus per-person tasks), ExitCase(employee, last day, reason, status).
- ReviewCycle and Review (self notes, manager notes, rating, status). organization.Assessment stays as the technical assessment record.
- DisciplinaryCase and DisciplinaryAction (restricted).
- HRRequest (self-service: change my details, ask for a letter, other).
- Approvals: ApprovalFlow(kind), ApprovalStep(order, approver type: line manager | role | named person | permission code), ApprovalRequest(kind, requester, subject, summary, status, current step), ApprovalAction(request, actor, decision, comment, at).
- Notification(user, message, link, kind, read_at).
- SensitiveAccessLog(user, employee, what was viewed, ip, at).

payroll:
- PayItem(name, kind earning | deduction | benefit, flags for taxable and statutory base, is_active). SalaryStructure and SalaryStructureLine (default amounts or percent of basic).
- Compensation(employee, effective_from, structure, basic_salary, approval, note) and EmployeePayItem(employee, item, amount, effective_from, effective_to).
- VariablePay(employee, month, kind overtime | bonus | other, hours or amount, status, approval).
- Loan(employee, kind loan | advance, principal, installment, first month, status, approval) and LoanInstallment(loan, month, amount, status).
- Statutory: RuleSet(kind, effective_from, effective_to, source name, source URL, source date, status draft | verified, verified_by, verified_on), RuleBand(rule set, lower, upper, rate, fixed amount), RuleParam(rule set, key, value, label). All rates, bands, caps and reliefs are data, never code.
- PayrollRun(month, status, prepared_by, approval, frozen rules snapshot), PayrollLine(run, employee, employment snapshot, gross, deductions, take-home pay, steps, flags new_joiner | leaver | big_change), PayrollLineItem(line, label, amount, kind, explanation).
- Payslip (generated from an approved line, then immutable) and PayrollPayment(line, method bank, reference, paid_on, recorded_by).
- Statutory reports are generated from approved lines (CSV and printable), with no extra tables.

## 7. Permissions

New catalogue groups (added with one tiny commit once the other lane's catalogue change has landed):

People: access, view_records, edit_records, hire, manage_positions, manage_leave_policy, manage_attendance, import_attendance, view_contracts, manage_contracts, view_documents, manage_documents, manage_recruitment, manage_onboarding, manage_offboarding, view_reviews, manage_reviews, view_discipline, manage_discipline, view_sensitive_ids, manage_approval_flows.

Payroll: access, view_salaries, edit_compensation, manage_items, manage_loans, run_payroll, approve_payroll, mark_paid, view_all_payslips, manage_statutory_rules, view_reports.

Not code based:
- Self-service: any signed-in user with an employee profile sees and changes only their own data.
- Managers: derived from the supervisor link. A manager sees their direct reports' leave, attendance and team list. Managers do NOT see salaries, bank details, IDs, contracts or disciplinary records unless given a code.

The "hr" role is seeded with the People codes by a data migration inside the hr app (so no accounts migration is needed). Payroll codes are granted to nobody by default and are assigned in the Roles screen.

MODULE_ACCESS, MODULE_ACTIONS and DERIVE get "people" and "payroll" entries so the existing sidebar and dashboard logic keep working.

## 8. Sensitive data

- Encrypt national ID, KRA PIN, NSSF and SHA numbers and bank account numbers at rest with the vault. Back up SECRETS_ENCRYPTION_KEY separately: losing it means losing those fields.
- Sensitive fields live in EmployeePrivate, never in the serializers shared with the directory. Encrypted values are shown masked unless the caller holds the code, and every reveal writes a SensitiveAccessLog row.
- Documents are stored in a private folder outside MEDIA_ROOT and are served only by an authorised endpoint that checks the permission (or ownership) and writes a log row. Never public media.
- audit/signals.py gets a per-model SENSITIVE_FIELDS mask (tiny commit) so amounts and identifiers show as "hidden" in the audit log.
- Salary amounts are returned only to callers with payroll.view_salaries, and to the employee for their own record.

## 9. Approval engine

- One generic engine for every request kind: time off, loan or advance, pay change, position change, hire, exit, payroll run.
- Each kind has a flow of ordered steps. A step names who approves: the line manager, a role, a named person (for example Steve) or anyone with a permission code. Flows are editable by anyone with people.manage_approval_flows.
- Nobody approves their own request. If the only possible approver is the requester, the step moves to the next approver and the skip is logged.
- Outcomes: Waiting for approval, Approved, Sent back (with a comment), Rejected, Cancelled. Every action is stored in ApprovalAction and shown on the request page.
- On final approval the engine calls a handler for that kind: for example creating the EmploymentRecord or Compensation row, or posting leave ledger entries.
- CONFIRMED defaults (D3): time off is approved by the line manager if there is one, otherwise HR; loans and advances by HR then Steve; pay or position changes prepared by HR and approved by Steve; payroll runs prepared by HR or Payroll and approved by Steve.

## 10. Notifications

hr.Notification plus /api/v1/me/notifications/. In-app only at first (bell and an unread count), written when something needs a person's action or when their request is decided. The existing bell is meeting specific, so reusing it needs a tiny, documented contract with the meetings lane. Email or SMS can be added later.

## 11. Navigation by role

A small endpoint (/api/v1/me/context/) returns has_profile, is_manager, can_hr and can_payroll. The sidebar then shows:
- Everyone with a profile: "My space" (my details, time off, attendance, payslips, documents, requests).
- Managers: "My team".
- HR: "People". Payroll users: "Payroll".
- Nobody sees menus they cannot use. The existing Team directory and Meetings stay for roles that already have them (see D5).
This needs one tiny edit to dashboard-shell.tsx, after the other lane's pending change lands.

## 12. Plain-language UI kit (new, built in Phase 1 and reused after)

- Wizard: steps with a visible progress bar, Back and Next, one question group per step, saves a draft.
- Explain: wraps any calculated number; click shows "How this was worked out" as plain numbered steps.
- Plain status labels: an override map in StatusBadge for Waiting for approval, Approved, Paid, Sent back, and similar (tiny commit to a hot file).
- Reuse: ConfirmDialog (the other lane's pending file), EmptyState with one action, StatTile, DataTable with search.
- Self-service pages: one column, large touch targets, no horizontal scrolling.

## 13. Statutory payroll: how we will stay honest

- Rule families to check against official sources: PAYE (bands, personal relief, other reliefs and allowable deductions), NSSF (tiers and limits), SHIF, the Affordable Housing Levy, and employer levies such as NITA.
- None of these figures will come from memory. In Phase 5 I look up the current KRA, NSSF and SHA publications, show you what I found with links and dates, and enter them as effective-dated RuleSet data with their source.
- Tests use worked examples taken from the official sources, plus edge cases (band boundaries, tier limits, mid-month joiners and leavers).
- A rule set starts as "draft". Payroll screens show "Rules not yet checked by an accountant" until a person marks it verified. Pro-rating for part months is a configurable rule that the accountant must confirm.
- A qualified accountant or HR professional must check the calculations before the first real payroll run. We do not call this compliant until that has happened.

## 14. Phases

Each phase ends with: full backend test suite, tsc clean, a real user trying it, then merge to main. Work is one step per message with a test checklist and a commit command.

Phase 1: Shared employee record
- 1.1 Environment (backend venv, frontend dependencies for the worktree).
- 1.2 People permission codes and MODULE_ACCESS entries (tiny commit).
- 1.3 hr and payroll app skeletons, settings and urls (tiny commit).
- 1.4 Backup, then additive migrations: Department.parent, EmployeeProfile additions, Position, EmploymentRecord, EmployeePrivate with encrypted fields, copy of national_id.
- 1.5 Audit masking and SensitiveAccessLog (tiny commit).
- 1.6 APIs and tests: directory, profile, employment history, private details.
- 1.7 Frontend: the Wizard and Explain parts, role-based navigation, People directory and profile, the 4-step hire wizard (Person, Job, Bank and IDs, Check and create), My space home.
- Done when: HR hires someone through the 4-step wizard on first try; an employee sees only My space; a manager does not see salaries or IDs.

Phase 2: Approvals, notifications, leave and attendance
- Approval engine and flow editor, notifications bell, leave types, policy, balance ledger, request wizard (phone first), manager and HR approval, attendance entry and Connecteam CSV import.
- Done when: a new employee requests time off in under 30 seconds on a phone, and the balance explains itself.

Phase 3: Contracts, documents, recruitment, onboarding, offboarding
Phase 4: Performance reviews and disciplinary management
Phase 5: Payroll foundation (pay items, structures, effective-dated compensation, statutory rules engine with sources)
Phase 6: Variable pay, loans, monthly payroll run wizard (draft, review with exceptions, approve, paid), payslips (printable, PDF through the browser first), payment records and a bank payment CSV, statutory reports
Phase 7: Dashboards, polish, accessibility, phone testing, usability pass with real staff

## 15. Decisions (answered 2026-11-25)

- D1. Salary and sensitive-ID codes are held only by roles assigned on purpose. Implication: these codes are excluded from the automatic grant to super-admin and administrator (tiny edit to accounts/permissions.py in Phase 1.2). The Django superuser flag stays for the developer only.
- D2. Leave policy is editable data, checked against the Employment Act before first use.
- D3. Approval defaults in section 9 confirmed.
- D4. HR person is Caroline Andela, who works closely with Steve. She has no account yet, so she is created through the hire wizard and given the hr role. No backup named yet. Proposed fallback (change if wrong): a step whose approver is the requester goes to the next step; Caroline's own requests go to Steve and Steve's own requests go to Caroline, so nothing gets stuck. During development the developer account keeps the hr role for testing; remove it before real use.
- D5. Team and Meetings stay on the sidebar for roles that already have them.
- D6. Bank is Co-op or Stanbic. Phase 6 starts with a generic payment CSV, then we match that bank's current bulk-upload template.
- D7. No Connecteam export yet. The import has a column-mapping step, so it works once a real export exists.
- D8. Payslip PDF through browser Print to PDF first.

Original questions, kept for reference:

- D1. Should super-admin and administrator roles see salaries? Today those roles get every code. I recommend payroll.view_salaries is held only by roles you assign on purpose.
- D2. Leave policy: annual days, sick days, other types, carry-over, and whether new joiners earn leave monthly or get the full amount upfront. Entered as editable data, and checked against the Employment Act before first use.
- D3. Confirm or change the PROPOSED approval defaults in section 9.
- D4. Who is the HR person today (which user holds the "hr" role)?
- D5. Should plain employees keep Team and Meetings in the sidebar, or reach them from My space only?
- D6. Which bank, and do you need a bulk-payment file for it? Phase 6 starts with a generic CSV.
- D7. A sample Connecteam export (when you have one) so the import maps real column names.
- D8. Payslip PDF: browser Print to PDF first (no new dependency). Server-side PDF later if wanted.

## 16. Risks and blockers

- Another lane's uncommitted changes to catalogue.py and dashboard-shell.tsx must land before this lane edits them.
- Losing SECRETS_ENCRYPTION_KEY makes encrypted fields unrecoverable. Keep a separate backup of it.
- Two machines hold their own databases. Each migration needs backup, migrate --plan and migrate on each.
- Statutory figures are unverified until Phase 5 research and an accountant's check.
- The worktree needs frontend dependencies installed before any frontend work.