"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { CalendarCheck, CalendarDays, CalendarX, Clock, ListChecks, Users } from "lucide-react";
import { StatTile } from "@/components/ui/stat-tile";
import { fetchAllActionItems, fetchMeetingStats, fetchMeetings, type Meeting } from "@/lib/meetings-api";
import { fmtDate, fmtTime } from "@/lib/meeting-ui";
import { shortDate } from "@/lib/task-ui";

function Panel({ title, href, children }: { title: string; href?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-card border border-line bg-surface p-4 shadow-sm">
      <header className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-ink">{title}</h2>
        {href && (
          <Link href={href} className="text-xs text-brand-700 hover:underline">
            View all
          </Link>
        )}
      </header>
      {children}
    </section>
  );
}

function MeetingList({ meetings, loading }: { meetings: Meeting[] | undefined; loading: boolean }) {
  if (loading) return <p className="text-xs text-muted">Loading…</p>;
  if (!meetings || meetings.length === 0) return <p className="text-xs text-muted">Nothing to show.</p>;
  return (
    <ul className="divide-y divide-gray-100">
      {meetings.slice(0, 5).map((m) => (
        <li key={m.id} className="py-2">
          <Link href={`/dashboard/meetings/${m.id}`} className="block hover:underline">
            <p className="truncate text-sm font-medium text-ink">{m.title}</p>
            <p className="text-xs text-muted">
              {fmtDate(m.start_at, m.timezone)} · {fmtTime(m.start_at, m.timezone)}–{fmtTime(m.end_at, m.timezone)} ·{" "}
              {m.organizer_name}
            </p>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function MeetingsDashboard() {
  const stats = useQuery({ queryKey: ["meetings-stats"], queryFn: fetchMeetingStats });
  const upcoming = useQuery({
    queryKey: ["meetings", "dash-upcoming"],
    queryFn: () => fetchMeetings({ scope: "upcoming", ordering: "start_at" }),
  });
  const today = useQuery({
    queryKey: ["meetings", "dash-today"],
    queryFn: () => fetchMeetings({ scope: "today", ordering: "start_at" }),
  });
  const recent = useQuery({
    queryKey: ["meetings", "dash-recent"],
    queryFn: () => fetchMeetings({ status: "completed", ordering: "-start_at" }),
  });
  const needMinutes = useQuery({
    queryKey: ["meetings", "dash-minutes"],
    queryFn: () => fetchMeetings({ needs_minutes: "1", ordering: "-start_at" }),
  });
  const actions = useQuery({
    queryKey: ["all-action-items", "dash-open"],
    queryFn: () => fetchAllActionItems({ open: "1" }),
  });

  const s = stats.data;
  return (
    <div className="space-y-5">
      {s && s.my_pending_invitations > 0 && (
        <Link
          href="/dashboard/meetings/mine"
          className="block rounded-card border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 hover:bg-amber-100"
        >
          You have {s.my_pending_invitations} meeting invitation{s.my_pending_invitations === 1 ? "" : "s"} awaiting
          your response.
        </Link>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-6">
        <StatTile icon={CalendarDays} label="Total meetings" value={s?.total ?? "…"} color="navy" href="/dashboard/meetings" />
        <StatTile icon={Clock} label="Upcoming" value={s?.upcoming ?? "…"} color="blue" href="/dashboard/meetings/upcoming" />
        <StatTile icon={Users} label="Today's meetings" value={s?.today ?? "…"} color="teal" href="/dashboard/meetings/today" />
        <StatTile icon={CalendarCheck} label="Completed" value={s?.completed ?? "…"} color="green" />
        <StatTile icon={CalendarX} label="Cancelled" value={s?.cancelled ?? "…"} color="red" />
        <StatTile
          icon={ListChecks}
          label="Pending action items"
          value={s?.pending_action_items ?? "…"}
          color="orange"
          href="/dashboard/meetings/action-items"
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-3">
        <Panel title="Upcoming meetings" href="/dashboard/meetings/upcoming">
          <MeetingList meetings={upcoming.data?.results} loading={upcoming.isLoading} />
        </Panel>
        <Panel title="Today's schedule" href="/dashboard/meetings/today">
          <MeetingList meetings={today.data?.results} loading={today.isLoading} />
        </Panel>
        <Panel title="Recently completed">
          <MeetingList meetings={recent.data?.results} loading={recent.isLoading} />
        </Panel>
        <Panel title={`Meetings requiring minutes${s ? ` (${s.missing_minutes})` : ""}`} href="/dashboard/meetings/minutes">
          <MeetingList meetings={needMinutes.data?.results} loading={needMinutes.isLoading} />
        </Panel>
        <Panel title="Outstanding action items" href="/dashboard/meetings/action-items">
          {actions.isLoading ? (
            <p className="text-xs text-muted">Loading…</p>
          ) : !actions.data || actions.data.results.length === 0 ? (
            <p className="text-xs text-muted">Nothing to show.</p>
          ) : (
            <ul className="divide-y divide-gray-100">
              {actions.data.results.slice(0, 5).map((t) => (
                <li key={t.id} className="py-2">
                  <p className="truncate text-sm font-medium text-ink">{t.title}</p>
                  <p className="text-xs text-muted">
                    {t.assignee_name || "Unassigned"} · due {shortDate(t.due_date)}
                    {t.is_overdue && <span className="font-medium text-red-600"> · overdue</span>}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </div>
  );
}
