# Codverts Ops: instructions for Codex

Django 6 API in backend/apps/*, Next.js 16 + Tailwind 4 + React Query in frontend/.
Read docs/WORKSTREAMS.md first (lanes, hot files, decisions).

## Working rules
- Work in small steps. After each step say what changed, give a test checklist, then give the exact commit command. Do not commit, push or merge until the user says so.
- Commit named files only (`git add <paths>`), never `git add -A`.
- `git pull --rebase origin main` before patching and before pushing. Never use a plain `git push` on a feature branch: name the branch.
- Edit existing files with the smallest change that works, and check that the text you expect is really there before replacing it.
- No em-dashes anywhere: not in code, comments, docs or chat.
- Hot files get tiny commits, nothing else in them: backend `config/settings.py`, `config/urls.py`, `accounts/permissions.py`, `accounts/catalogue.py`, `audit/signals.py`, `accounts/dashboard.py`; frontend `src/lib/types.ts`, `src/components/dashboard-shell.tsx`, `src/app/globals.css`, `src/components/ui/*`, `src/lib/format.ts`.
- Do not edit another lane's app (see WORKSTREAMS.md) except through a tiny, documented contract.
- Ask the user before: changing a port or database, running `migrate` on the real database, pushing to `main`, or editing a hot file.

## Commands
- Backend tests for one app: `cd backend && ./venv/bin/python manage.py test apps.<app> --noinput`. The full suite takes 9 to 11 minutes: run it only before merging a phase.
- Frontend: `cd frontend && npx next typegen && npx tsc --noEmit -p .` (typegen creates the generated LayoutProps type).
- Always check `makemigrations --check --dry-run` and `migrate --plan` (both read-only) after model changes.

## Safety
- Never run a plain `migrate`. Back up first, then `migrate --plan`, then `migrate`. Backup (run from the main checkout, where the compose project lives):
  `cd ~/Documents/Codverts-projects/Codverts-internal-system && docker compose exec -T db pg_dump -U codverts -Fc codverts_ops > ~/codverts_backup_$(date +%F_%H%M).dump`
- Never run `docker compose up` from a worktree: it has the same container name and port 5435 as the main checkout's database.
- Until a branch merges, schema changes are additive only (new tables, new nullable columns, `db_default` on new text columns), so the other lane's older code keeps working on the same database.
- Two machines each hold their own database: every migration needs backup, `migrate --plan` and `migrate` on each.

## UI conventions
- Use `src/components/ui/*`. Status colours live in `StatusBadge`: do not add local colour maps.
- Register pages follow `src/app/dashboard/admin/users/page.tsx`. Money: `formatMoney`. Dates: `formatDate`. API errors: `firstError`. Permission checks: `useCan` and `Can`. Text sizes are in px because html font-size is 125%.

## Sensitive data
Salary, bank details, national ID, KRA PIN, NSSF and SHA numbers, contracts, disciplinary records and documents are sensitive personal data. They are visible only with a specific permission code. Never put them in a shared serializer, a log line, an audit change record or an error message.

## People and Payroll lane
Read `docs/PEOPLE_PAYROLL.md` (the approved plan) and `docs/PEOPLE_PAYROLL_HANDOVER.md` (current state and next steps) before doing anything in `hr`, `payroll` or `organization`.