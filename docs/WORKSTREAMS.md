# Workstreams

Codverts Ops is built by two chats in parallel. This file is the shared contract. Read it before starting.

## Lanes

| Lane | Owns (Django apps) | Builds |
|---|---|---|
| **A. Delivery** | `projects`, `systems` | Systems list and page (phases, tasks, team, modules, deployments, handover), Tasks, Meetings |
| **B. Billing and Sales** | `finance`, `sales`, `clients` | Invoice-first flow, removing Opportunities, Leads, Clients, Sales Orders, Invoices pages |
| **C. Platform** (whoever is free) | `accounts`, `organization`, `audit` | Roles, Departments, Audit Logs, Team, dashboard |

## Rules

1. **One chat per Django app for migrations.** Two chats creating migrations in one app leave two "latest" migrations and Django refuses to run.
2. **Hot files get tiny commits, pushed immediately,** never batched with other work:
   - frontend: `src/lib/types.ts`, `src/components/dashboard-shell.tsx`, `src/app/globals.css`, `src/components/ui/*`, `src/lib/format.ts`
   - backend: `config/settings.py`, `config/urls.py`, `accounts/permissions.py`, `audit/signals.py`, `accounts/dashboard.py`
3. `git pull --rebase` before every patch and before every push.
4. Commit named files only (`git add <paths>`), never `git add -A`.
5. Run the lane's tests before pushing. Run the full suite (`manage.py test --noinput`) when a migration is involved.
6. Back up the database before running a migration that changes data (see Safety).

## Contract between lanes

Lane B builds `frontend/src/components/invoice-picker.tsx` and an "unlinked" filter on `GET /api/v1/invoices/`.
Lane A uses them in the New system form. Until they exist, that form has no invoice field.

## Decisions so far

- A "system" and a "project" are the same thing. One list, called **Systems**. URLs stay `/dashboard/projects/...` for now.
- Two kinds: **Custom** (built for one client, fixed price, can be based on an existing system) and **SaaS** (our own platform, no single client, many subscriber deployments with plan and monthly price).
- A paid new feature on an existing system is a **new entry**, optionally linked with **Based on**.
- Both kinds share five core modules: User Management, Device Inventory, POS, Commissions and Incentives, Reports.
- **Invoices come first.** They are created separately, then linked to the system.
- Invoices are created only on the Invoices page (`/dashboard/invoices/new`). A system links one or more existing invoices (`invoice` on project create/update, `InvoicePicker`, `GET /api/v1/invoices/?unlinked=true`). `POST /invoices/from-project/` and the Create Invoice button on systems are removed.
- Leads and Opportunities are removed (migrations `sales.0004` and `0005`; `0004` refuses to run if the database still holds leads or opportunities). A quotation now belongs to a client (`Quotation.client`) and is created from the client's page. After pulling: back up, `migrate --plan`, then `migrate`.
- Sidebar group is **Delivery**. Light mode only.

## Conventions

- UI: use `src/components/ui/*` (Button, Badge, StatusBadge, Modal, Field...). Status colours live in `StatusBadge`; do not add local colour maps.
- Register pages follow `src/app/dashboard/admin/users/page.tsx` (header bar, toolbar, compact table, footer).
- Money: `formatMoney`. Dates: `formatDate`. API errors: `firstError`.
- Tests: `cd backend && ./venv/bin/python manage.py test <app> --noinput`. Frontend: `cd frontend && npx tsc --noEmit -p .`

## Safety

- Codverts Ops is not deployed yet, but two machines each hold their own database. After pulling migrations on a machine: back up, then `manage.py migrate --plan`, then `migrate`.
- Back up through the container (the host `pg_dump` is older than the server):
  `docker compose exec -T db pg_dump -U codverts -Fc codverts_ops > ~/codverts_backup_$(date +%F_%H%M).dump`

## Status

- Done: API for merged systems and projects (modules and deployments belong to a project, optional client for SaaS, `kind`, `based_on`), phases, tasks.
- Lane A next: Modules and Deployments tabs on the project page, Systems list and New form, remove the old Systems pages.
- Lane B next: standalone New invoice page, invoice picker, remove Opportunities, restyle lists.
