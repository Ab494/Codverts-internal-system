# People and Payroll: handover to Codex

Written 2026-11-27 at the end of a chat-based session. Read CLAUDE.md, docs/WORKSTREAMS.md and docs/PEOPLE_PAYROLL.md (the approved plan) first. This file holds the live state and the next steps. Update it as you go.

## Where things are
- Worktree: ~/Documents/Codverts-projects/Codverts-people (git worktree of ../Codverts-internal-system), branch feature/people-payroll, tracking origin/feature/people-payroll.
- Already on origin/main (up to commit d7d1db9): the plan and decisions docs, empty `hr` and `payroll` apps registered in settings, People and Payroll permission codes with `SENSITIVE_CODES`, full-access roles no longer receiving sensitive codes automatically, the data migration `hr.0001_grant_people_codes`, and the updated accounts tests.
- On the branch only (pushed): `1001d9c` organization.0003_people_fields (Department.parent; EmployeeProfile date_of_birth, probation_ends_on, emergency contact name and phone, with db_default on the two text fields).
- Step 1.4b-1 is committed as `5db16e6`. All 20 HR tests for this step passed on in-memory SQLite.
- Step 1.4b-2 is committed as `0bb27cb`. All 28 HR tests passed on in-memory SQLite. The shared database rollout on this machine is complete.
- Step 1.5 is committed as `802ba3a` and `117fee0`. Applied `hr.0004_sensitive_access_log` on this machine after validating the backup at `/tmp/codverts-pre-hr0004-7Kk3IXM0.dump`. The access-log table was verified and the migration plan was empty at that point.
- Step 1.6 adds the People API under `/api/v1/people/employees/`.
- Step 1.7 has started. The People directory and employee profile are available at `/dashboard/people`. The profile includes employment history, masked identifiers and an audited reveal for users with the sensitive-ID permission.
- The four-step hire wizard is at `/dashboard/people/new` for users with `people.hire`. It can attach an unassigned account or create an employee account with an initial password. The API saves the account, profile, employment record and private details in one transaction. Creating a position also requires `people.manage_positions`. Wizard input stays in memory until submission.
- My space is a sidebar dropdown for accounts with an employee profile. It links to My details at `/dashboard/my-space` and Leave at `/dashboard/my-space/time-off`. `/api/v1/me/context/` provides navigation flags. `/api/v1/me/profile/` is read-only and locates the employee through the authenticated account.
- My details shows a profile banner and read-only Overview, Employment, and Personal info tabs. The request button is on Leave, which stays a separate page under My space.
- Leave shows a searchable, paginated application register on desktop and a stacked list on phones. Apply for leave opens the existing modal. View opens the details of an existing request.
- HR → Time off uses a searchable register with Waiting for approval and Reviewed views. Reviewed includes decisions for HR fallback requests and decisions made by the signed-in HR reviewer, even after a reporting-line change. View opens the request and shows its decision, reviewer, and decision date when available. Managers still see their direct-report queue.
- HR → Leave policies lets users with `people.manage_leave_policy` add or disable leave types and set rules by effective date. Rules specify eligible employment types and whether to count calendar days or Monday through Friday. The employee form uses the rule effective on the first day off, and new requests retain the name and day count used at submission. Applied `hr.0007_leave_policies` on this machine after validating the backup at `/tmp/codverts-pre-hr0007-yjrgccbo.dump`. Verified the five starter policies and three preserved requests. Django was restarted on port 8083 and no migrations remained pending.
- Leave policies now have an optional yearly allowance. The Leave balances button in My space → Leave opens the current calendar year's allowance, approved days, pending days, and days left. Approved requests reduce the balance. Requests spanning two years are counted in each year with the saved day-count rule. Applied `hr.0008_leave_yearly_allowance` after validating the backup at `/tmp/codverts-pre-hr0008-p8FwiQYd.dump`. Verified balance calculation for four profiles and five leave rules, confirmed no migrations were pending, and restarted Django on port 8083.
- The dashboard bell shows in-app leave and meeting notifications. New leave requests notify the active supervisor or explicitly assigned HR reviewers. A decision clears the request's review notices from the unread count and notifies the employee. Applied `hr.0009_leave_notifications` after validating the backup at `/tmp/codverts-pre-hr0009-Vz4TWUZs.dump`. Verified the new table and authentication on the list and unread-count endpoints. The migration plan was empty and Django was restarted on port 8083.
- HR → Attendance provides manual clock-in and clock-out entry and corrections for users with `people.manage_attendance`. The register shows Nairobi times, source, and a breakdown of elapsed hours. Overnight shifts are supported and overlapping entries for the same employee are rejected. Applied `hr.0010_attendance_records` after validating the backup at `/tmp/codverts-pre-hr0010-3VKPLEvc.dump`. Verified the new table and authenticated API, confirmed no pending migrations, and restarted Django on port 8083.
- My team is available at `/dashboard/my-team` for accounts with direct reports whose employment is still open. `/api/v1/me/team/` returns only the signed-in manager's direct reports and basic directory fields. Team and Meetings keep their existing access rules.
- Phase 1 UI includes plain-language status labels and a reusable `Explain` disclosure. The My team count opens a short explanation of who was counted.
- The dashboard groups People under HR. The dropdown lists the planned HR areas under Coming soon until they have working screens. My space and My team stay separate.
- Time off adds a date request and status history under My space, direct-report review under My team, and the HR fallback queue under HR. Applied `hr.0005_time_off_requests` on this machine after validating the backup at `/tmp/codverts-pre-hr0005-yPQ8F42e.dump`. Verified the request table, the explicit HR approval grant, and an empty migration plan. Django was restarted on port 8083.
- Leave applications now use a modal for start and end dates, a calculated calendar-day count, leave type and an optional reason. Reviewers can see the reason for requests they can approve. Applied `hr.0006_time_off_leave_details` on this machine after validating the backup at `/tmp/codverts-pre-hr0006-Hnx59DZt.dump`. Verified the new columns, the calculated day count, and that the existing request was preserved. The migration plan is empty and Django was restarted on port 8083.
- Environment: `backend/venv` (Python 3.13) and `frontend/node_modules` exist in the worktree. Baseline when last measured: 325 backend tests OK on main.
- Database on this machine: `codverts_ops`, in container `codverts_ops_db` on port 5435. Applied `organization.0003` and `hr.0001` through `hr.0003` after validating the backup at `/tmp/codverts-pre-hr-bZDEmsDO.dump`. The final migration plan was empty. Verified three employee profiles, one employment record per profile, and one encrypted national ID against the legacy value. The other machine's database still requires its own backup, migration plan, migration, and verification.

## Decisions (all approved by the user)
- D1 Salary and sensitive-ID codes are only held by roles assigned on purpose. Full-access roles (super-admin, administrator) do not get them automatically. The Django superuser flag still sees everything and is for the developer only.
- D2 Leave policy is editable data, checked against the Employment Act before first use.
- D3 Approvals: time off by line manager, else HR; loans and advances by HR then Steve; pay or position changes prepared by HR and approved by Steve; payroll runs approved by Steve. Nobody approves their own request: it moves to the next approver. Caroline's own requests go to Steve, Steve's go to Caroline.
- D4 HR person is Caroline Andela. She and Steve have no accounts yet: create them through the hire wizard and give Caroline the `hr` role. The `hr` role currently sits on the developer account for testing: remove it before real use.
- D5 Team and Meetings stay on the sidebar for roles that already have them.
- D6 Bank is Co-op or Stanbic. Phase 6 starts with a generic payment CSV, then match that bank's current bulk-upload template.
- D7 No Connecteam export yet. The attendance import has a column-mapping step.
- D8 Payslip PDF through browser Print to PDF first.
- Full bank account numbers are visible only with `people.view_sensitive_ids` (everyone else sees the masked form). Open question for the user: should the super-admin ROLE also hold that code? It was left unchanged. If yes, add it on purpose (a small grant migration or the Roles screen).
- 5 to 10 staff, paid monthly, by bank. Attendance can be imported or entered (each record has a source). Payslips reuse COMPANY details and the logo (`frontend/src/lib/company.ts`, `public/logo.jpg`).
- Statutory payroll (Phase 5): look up current official KRA, NSSF and SHA sources, show the user, store every rate and band as effective-dated data with its source. Never rely on memory. A qualified accountant must verify before the first real run. Do not call it compliant until then.

## Design facts already built
- `EmployeePrivate` stores identifiers only as ciphertext (`*_enc`) plus `*_last4`, using `apps/projects/vault.py` and `SECRETS_ENCRYPTION_KEY`. Always use `set_secret`, `get_secret`, `masked`. National ID and KRA PIN also have a keyed hash for duplicate checks, with partial unique constraints.
- `EmploymentRecord` is append-only. The employment on a day is the record with the latest `effective_from` on or before it (later id wins a tie). To fix a mistake, add a record with reason "correction".
- The loss of `SECRETS_ENCRYPTION_KEY` makes encrypted fields unrecoverable: tell the user to keep a separate copy.

## Next steps
1. Step 1.4b-2 implementation:
   - `apps/hr/services.py`: `employment_as_of(employee, on=None)`, `apply_due_records(employee=None, today=None)` (updates the cached EmployeeProfile department, supervisor, employment_type, employment_status, and job_title from the position title when set; returns a count), and `add_employment_record(...)` (create then apply).
   - Backfill data migration `hr.0003`: one EmploymentRecord (reason hired) per existing profile, dated from `date_hired` else the creation date, copying department, supervisor, type and status. Copy any non-empty `EmployeeProfile.national_id` into `EmployeePrivate`, encrypted. Fail loudly if the key is missing and any ID exists. Use the vault and a frozen inline blind-index function: do not import live helpers into a migration. Keep the old plaintext column until a later, verified migration blanks and then drops it.
   - A management command `apply_employment_changes` for a daily run.
   - Tests cover the services, daily command and backfill. The rollout on this machine is complete. Resolve duplicate legacy national IDs before retrying on another database if the backfill stops on a duplicate.
2. Step 1.5: the audit signal masks sensitive profile and HR fields and tracks `RolePermission` changes. Commit `audit/signals.py` on its own. `SensitiveAccessLog` records who viewed which employee's protected data and when. Add masks for salary fields when the payroll models are introduced, before enabling audit tracking for those models.
3. Step 1.6: the read-only People directory and profile, employment history, and masked private details use `people.view_records`. The POST to `private-details/reveal/` uses `people.view_sensitive_ids` and logs each successful reveal. The legacy employee profile API exposes only the masked national ID from `EmployeePrivate`, and accepts no national ID writes.
4. Phase 1 acceptance: have someone who has never used the screens try the hire wizard, My space, and My team without coaching. The context API exposes the payroll flag for navigation when the Payroll screens are ready.
5. Phase 2: try manual attendance entry and correction in the browser. Then use a sample Connecteam export to plan the import and column mapping. Continue the shared approval work in docs/PEOPLE_PAYROLL.md section 14.

## Gotchas learned
- `accounts/test_roles_api.py` hard-codes the number of catalogue groups (13). Adding a catalogue group changes it.
- `test_role_permissions.py` compares against the frozen conversion migration 0005: new codes added later must be excluded there, as the finance codes and People and Payroll codes already are.
- Rebase conflicts happened in `accounts/catalogue.py` and `test_role_permissions.py` because both lanes edit them. Rebase often and keep commits to hot files tiny.
- `git push origin <sha>:main` fast-forwards main after the full suite passes. It was done this way for the first merge.
- The user's second machine scrambles long heredocs in the terminal: for long files, open the file in the editor and paste.
- Existing users: `Codverts Systems` (superuser, has a profile), `Evans Vanso` (developer, hr, support, technicaldevops, no profile), `Evans Cheruiyot` (developer, support, has a profile). Roles `hr`, `employee`, `administrator` and `super-admin` already exist.

## Open items for the user
Super-admin role question above; Caroline and Steve accounts; a sample Connecteam export; the exact leave policy; the bank's bulk-upload template; the key backup; an accountant for the Phase 5 check.
