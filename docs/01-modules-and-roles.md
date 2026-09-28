# Codverts Internal Operations System: Modules and Roles

## Release 1 modules

| Module | Purpose | Django app |
|---|---|---|
| Accounts | Authentication, users, roles, permissions | accounts |
| Organization | Departments, job positions, employee profiles | organization |
| Audit | Immutable log of who did what and when | audit |
| Notifications | In-app and email notifications | notifications (later) |
| Settings | System-wide configuration | core (later) |
| Documents | File and document storage | documents (later) |

## Roles

| Role | Description |
|---|---|
| Super Admin | Full access, manages system settings and admins |
| Administrator | Manages users, roles, and departments |
| Finance | Invoices, payments, expenses (later releases) |
| HR | Employee records, leave, payroll (later releases) |
| Sales | Clients, leads, quotations (later releases) |
| Project Manager | Projects, tasks, milestones (later releases) |
| Developer | Assigned projects and tasks |
| Support | Tickets and client issue history |
| Technical/DevOps | Servers, domains, deployments |
| Employee | Own profile, own tasks, own leave |

## Release 1 permission matrix

Legend: C create, R read, U update, D delete, - no access

| Resource | Super Admin | Administrator | HR | Other roles |
|---|---|---|---|---|
| Users | CRUD | CRUD (not Super Admin) | R | Own profile only (R, U) |
| Roles and permissions | CRUD | R | - | - |
| Departments | CRUD | CRUD | R | R |
| Employee profiles | CRUD | CRUD | CRUD | Own profile (R, U limited) |
| Audit logs | R | R | - | - |
| System settings | CRUD | R | - | - |

## Design decisions

1. Custom User model from day one, using email as the login identifier.
2. Roles are database records, so permissions can change without a deploy.
3. Every create, update, delete, and login event writes to the audit log.
4. JWT authentication for the API, consumed by the Next.js frontend.
5. PostgreSQL for all environments, including local development.