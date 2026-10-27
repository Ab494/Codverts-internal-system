"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import type { LucideIcon } from "lucide-react";
import {
  AlertTriangle,
  ArrowRight,
  Building2,
  ClipboardCheck,
  FileText,
  FolderKanban,
  Receipt,
  ShoppingCart,
  Target,
  UserCheck,
  Users,
} from "lucide-react";
import { fetchDashboardSummary } from "@/lib/dashboard-api";
import { ListChecks } from "lucide-react";
import { STATUS_COLOR, STATUS_LABEL } from "@/lib/task-ui";

const CURRENCY = "KES";

function money(v: string | number) {
  const n = Number(v) || 0;
  return `${CURRENCY} ${n.toLocaleString("en-KE", { maximumFractionDigits: 0 })}`;
}

function label(s: string) {
  return s.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}

function shortDate(s: string | null) {
  if (!s) return "—";
  return new Date(s).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

function StatCard({
  icon: Icon,
  title,
  value,
  hint,
  href,
  color,
}: {
  icon: LucideIcon;
  title: string;
  value: string | number;
  hint?: string;
  href?: string;
  color: string;
}) {
  return (
    <div
      className="flex h-full flex-col overflow-hidden rounded-card text-white shadow-sm"
      style={{ backgroundColor: color }}
    >
      <div className="relative flex-1 p-4">
        <Icon className="absolute right-3 top-3 h-14 w-14 opacity-20" aria-hidden="true" />
        <div className="text-3xl font-bold">{value}</div>
        <div className="mt-1 text-sm">{title}</div>
        {hint && <div className="text-xs opacity-90">{hint}</div>}
      </div>
      {href ? (
        <Link
          href={href}
          className="flex items-center justify-center gap-1 bg-black/10 py-1.5 text-xs transition-colors hover:bg-black/20"
        >
          More info <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      ) : (
        <div className="bg-black/10 py-1.5 text-xs">&nbsp;</div>
      )}
    </div>
  );
}

function Panel({
  title,
  href,
  children,
}: {
  title: string;
  href?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-card border border-line bg-surface">
      <header className="flex items-center justify-between border-b border-line px-4 py-3">
        <h2 className="text-sm font-semibold text-ink">{title}</h2>
        {href && (
          <Link href={href} className="text-xs text-brand-600 hover:underline">
            View all
          </Link>
        )}
      </header>
      <div className="p-4">{children}</div>
    </section>
  );
}

function RevenueChart({ rows }: { rows: { month: string; total: string }[] }) {
  const W = 600;
  const H = 220;
  const padX = 8;
  const padTop = 24;
  const padBottom = 28;
  const plotH = H - padTop - padBottom;
  const values = rows.map((r) => Number(r.total) || 0);
  if (values.every((v) => v === 0)) {
    return <Empty text="No payments recorded in the last 6 months yet." />;
  }
  const max = Math.max(...values, 1);
  const slot = (W - padX * 2) / Math.max(rows.length, 1);
  const barW = slot * 0.6;
  const compact = new Intl.NumberFormat("en", { notation: "compact" });

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-60 w-full" role="img" aria-label="Revenue collected by month">
      <line x1={padX} x2={W - padX} y1={H - padBottom} y2={H - padBottom} className="stroke-gray-200" />
      {rows.map((r, i) => {
        const v = values[i];
        const h = (v / max) * plotH;
        const x = padX + i * slot + (slot - barW) / 2;
        const y = padTop + plotH - h;
        return (
          <g key={r.month}>
            <rect x={x} y={y} width={barW} height={Math.max(h, v > 0 ? 2 : 0)} rx={3} className="fill-[#17a2b8]" />
            {v > 0 && (
              <text x={x + barW / 2} y={y - 6} textAnchor="middle" className="fill-gray-500 text-[11px]">
                {compact.format(v)}
              </text>
            )}
            <text x={x + barW / 2} y={H - 8} textAnchor="middle" className="fill-gray-500 text-[11px]">
              {r.month.split(" ")[0]}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

function Empty({ text }: { text: string }) {
  return <p className="text-sm text-muted">{text}</p>;
}

export default function DashboardHome() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: fetchDashboardSummary,
  });

  if (isLoading) return <div className="p-6 text-sm text-muted">Loading dashboard…</div>;
  if (isError || !data) {
    return <div className="p-6 text-sm text-red-600">Could not load the dashboard. Try refreshing.</div>;
  }

  const { clients, sales, projects, finance, team, users, handovers, tasks } = data;

  if (!clients && !sales && !projects && !finance && !team && !users && !tasks) {
    return (
      <div className="p-6">
        <h1 className="mb-2 text-xl font-semibold text-ink">Dashboard</h1>
        <p className="text-sm text-gray-600">No sections are available for your role yet.</p>
      </div>
    );
  }

  return (
    <div className="space-y-6 p-6">
      <h1 className="text-xl font-semibold text-ink">Dashboard</h1>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {clients && (
          <StatCard icon={Building2} title="Clients" color="#17a2b8" value={clients.total}
            hint={`${clients.active} active`} href="/dashboard/clients" />
        )}
        {sales && (
          <>
            <StatCard icon={Target} title="Open leads" color="#28a745" value={sales.open_leads} href="/dashboard/leads" />
            <StatCard icon={FileText} title="Pending quotations" color="#fd7e14" value={sales.quotations_pending} />
            <StatCard icon={ShoppingCart} title="Open sales orders" color="#20c997" value={sales.open_orders}
              hint={money(sales.open_orders_value)} href="/dashboard/sales-orders" />
          </>
        )}
        {projects && (
          <StatCard icon={FolderKanban} title="Active projects" color="#2e9b78" value={projects.active}
            hint={`${projects.on_hold} on hold`} href="/dashboard/projects" />
        )}
        {finance && (
          <>
            <StatCard icon={Receipt} title="Unpaid invoices" color="#e615b4" value={finance.outstanding_count}
              hint={`${money(finance.outstanding_balance)} outstanding`} href="/dashboard/invoices" />
            <StatCard icon={AlertTriangle} title="Overdue invoices" color="#dc3545" value={finance.overdue_count} href="/dashboard/invoices" />
          </>
        )}
        {team && <StatCard icon={Users} title="Team size" color="#ffc107" value={team.total} href="/dashboard/team" />}
        {handovers && handovers.waiting_for_me > 0 && (
          <StatCard icon={ClipboardCheck} title="Handovers waiting for you" value={handovers.waiting_for_me}
            hint="Open the project to review" href="/dashboard/projects" color="#0d6efd" />
        )}
        {tasks && (
          <StatCard icon={ListChecks} title="My open tasks" color="#6f42c1" value={tasks.mine.open}
            hint={`${tasks.mine.due_today} due today, ${tasks.mine.overdue} overdue`}
            href={tasks.can_open ? "/dashboard/tasks" : undefined} />
        )}
        {tasks && tasks.team_overdue !== undefined && (
          <StatCard icon={AlertTriangle} title="Overdue tasks (team)" color="#c0392b" value={tasks.team_overdue}
            href="/dashboard/tasks" />
        )}
        {users && (
          <StatCard icon={UserCheck} title="Active users" color="#6610f2" value={users.active}
            hint={`${users.signed_in_7d} signed in, last 7 days`} href="/dashboard/admin/users" />
        )}
      </div>

      {tasks && (
        <Panel title="My tasks" href={tasks.can_open ? "/dashboard/tasks" : undefined}>
          <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              { name: "Due today", count: tasks.mine.due_today, alert: false },
              { name: "Due this week", count: tasks.mine.due_week, alert: false },
              { name: "Overdue", count: tasks.mine.overdue, alert: tasks.mine.overdue > 0 },
              { name: "Blocked", count: tasks.mine.blocked, alert: tasks.mine.blocked > 0 },
            ].map((c) => (
              <div key={c.name} className="rounded-control border border-line px-3 py-2">
                <div className={`text-xl font-semibold ${c.alert ? "text-red-600" : "text-ink"}`}>{c.count}</div>
                <div className="text-xs text-muted">{c.name}</div>
              </div>
            ))}
          </div>
          {tasks.mine.recent.length === 0 ? (
            <Empty text="No open tasks assigned to you." />
          ) : (
            <ul className="divide-y divide-line">
              {tasks.mine.recent.map((t) => (
                <li key={t.id} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                  <div className="min-w-0">
                    <div className="truncate font-medium text-ink">{t.title}</div>
                    <div className="truncate text-xs text-muted">{t.project_name}</div>
                  </div>
                  <div className="shrink-0 text-right">
                    <div className="flex items-center justify-end gap-1.5 text-ink">
                      <span
                        className="h-2 w-2 rounded-full"
                        style={{ backgroundColor: STATUS_COLOR[t.status] ?? "#6b7280" }}
                      />
                      {STATUS_LABEL[t.status] ?? label(t.status)} · {t.progress}%
                    </div>
                    <div className={`text-xs ${t.is_overdue ? "text-red-600" : "text-muted"}`}>
                      Due {shortDate(t.due_date)}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      )}

      {finance && (
        <Panel title="Revenue collected, last 6 months">
          <RevenueChart rows={finance.revenue_by_month} />
        </Panel>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        {finance && (
          <Panel title="Recent invoices" href="/dashboard/invoices">
            {finance.recent_invoices.length === 0 ? (
              <Empty text="No invoices yet." />
            ) : (
              <ul className="divide-y divide-line">
                {finance.recent_invoices.map((i) => (
                  <li key={i.id} className="flex items-center justify-between gap-3 py-2 text-sm">
                    <div className="min-w-0">
                      <div className="truncate font-medium text-ink">{i.reference}</div>
                      <div className="truncate text-xs text-muted">{i.client_name}</div>
                    </div>
                    <div className="shrink-0 text-right">
                      <div className="text-ink">{money(i.total)}</div>
                      <div className="text-xs text-muted">{label(i.status)}</div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        )}

        {projects && (
          <Panel title="Recent projects" href="/dashboard/projects">
            {projects.recent.length === 0 ? (
              <Empty text="No projects yet." />
            ) : (
              <ul className="divide-y divide-line">
                {projects.recent.map((p) => (
                  <li key={p.id} className="flex items-center justify-between gap-3 py-2 text-sm">
                    <div className="min-w-0">
                      <div className="truncate font-medium text-ink">{p.name}</div>
                      <div className="truncate text-xs text-muted">{p.client_name}</div>
                    </div>
                    <div className="shrink-0 text-right">
                      <div className="text-ink">{label(p.status)}</div>
                      <div className="text-xs text-muted">Due {shortDate(p.deadline)}</div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        )}
      </div>
    </div>
  );
}
