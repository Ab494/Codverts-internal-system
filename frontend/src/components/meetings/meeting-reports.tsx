"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CalendarCheck, CalendarX, Clock, Download, ListChecks, ScrollText } from "lucide-react";
import { PageHeader } from "@/components/ui/page-header";
import { StatTile } from "@/components/ui/stat-tile";
import { apiErrorText } from "@/lib/projects-api";
import {
  downloadMeetingsCsv, fetchLookups, fetchMeetingReport, fetchMeetingStats,
} from "@/lib/meetings-api";
import { ATTENDANCE_LABEL, MEETING_TYPES, fmtStamp } from "@/lib/meeting-ui";

const SELECT = "rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900";

function Breakdown({ title, rows }: { title: string; rows: { label: string; count: number }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.count));
  return (
    <section className="rounded-card border border-line bg-surface p-4 shadow-sm">
      <h2 className="mb-3 text-sm font-semibold text-ink">{title}</h2>
      {rows.length === 0 ? (
        <p className="text-xs text-muted">No data for this period.</p>
      ) : (
        <ul className="space-y-2">
          {rows.map((r) => (
            <li key={r.label}>
              <div className="flex justify-between text-xs text-gray-700">
                <span className="truncate">{r.label}</span>
                <span className="font-medium">{r.count}</span>
              </div>
              <div className="mt-1 h-1.5 rounded-full bg-gray-100">
                <div className="h-1.5 rounded-full bg-brand-700" style={{ width: `${(r.count / max) * 100}%` }} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function MeetingReports() {
  const stats = useQuery({ queryKey: ["meetings-stats"], queryFn: fetchMeetingStats });
  const { data: lookups } = useQuery({ queryKey: ["meeting-lookups"], queryFn: fetchLookups });
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [department, setDepartment] = useState("");
  const [type, setType] = useState("");

  const params = { date_from: dateFrom, date_to: dateTo, department, meeting_type: type };
  const allowed = stats.data?.permissions.can_view_reports;

  const report = useQuery({
    queryKey: ["meeting-report", params],
    queryFn: () => fetchMeetingReport(params),
    enabled: !!allowed,
  });
  const exportCsv = useMutation({
    mutationFn: () => downloadMeetingsCsv(params),
    meta: { success: "Report exported." },
  });

  if (stats.isLoading) return <p className="p-6 text-sm text-muted">Loading…</p>;
  if (!allowed) {
    return (
      <div className="p-6">
        <PageHeader title="Meeting Reports" />
        <p className="rounded-card border border-line bg-surface p-6 text-sm text-muted">
          Your role does not have access to meeting reports. Ask an administrator if you need it.
        </p>
      </div>
    );
  }

  const r = report.data;
  return (
    <div className="space-y-5 p-6">
      <PageHeader
        title="Meeting Reports"
        description="Based on the meetings you can see. Use the filters to narrow the period."
        actions={
          <button
            type="button"
            disabled={exportCsv.isPending}
            onClick={() => exportCsv.mutate()}
            className="flex items-center gap-1.5 rounded-control bg-ink px-3 py-2 text-sm font-medium text-white hover:opacity-90 disabled:opacity-50"
          >
            <Download className="h-4 w-4" aria-hidden="true" /> {exportCsv.isPending ? "Exporting…" : "Export CSV"}
          </button>
        }
      />
      {exportCsv.isError && <p className="text-xs text-red-600">{apiErrorText(exportCsv.error)}</p>}

      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-1.5 text-sm text-muted">
          From <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} className={SELECT} />
        </label>
        <label className="flex items-center gap-1.5 text-sm text-muted">
          To <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} className={SELECT} />
        </label>
        <select value={department} onChange={(e) => setDepartment(e.target.value)} className={SELECT}>
          <option value="">All departments</option>
          {lookups?.departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
        <select value={type} onChange={(e) => setType(e.target.value)} className={SELECT}>
          <option value="">All types</option>
          {MEETING_TYPES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </div>

      {report.isError && <p className="text-sm text-red-600">Could not load the report.</p>}
      {report.isLoading && <p className="text-sm text-muted">Loading report…</p>}

      {r && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-6">
            <StatTile icon={CalendarCheck} label="Meetings held" value={r.held} hint={`${r.total} in total`} color="green" />
            <StatTile icon={CalendarX} label="Cancelled" value={r.cancelled} color="red" />
            <StatTile icon={Clock} label="Rescheduled" value={r.rescheduled} color="blue" />
            <StatTile icon={ScrollText} label="Missing minutes" value={r.missing_minutes_count} color="orange" />
            <StatTile icon={ListChecks} label="Outstanding actions" value={r.action_items.outstanding} color="pink" />
            <StatTile icon={CalendarCheck} label="Completed actions" value={r.action_items.completed} color="teal" />
          </div>

          <div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-3">
            <Breakdown title="Meetings by type" rows={r.by_type.map((x) => ({ label: x.label, count: x.count }))} />
            <Breakdown title="Meetings by department" rows={r.by_department.map((x) => ({ label: x.department, count: x.count }))} />
            <Breakdown title="Meetings organized by user" rows={r.by_organizer.map((x) => ({ label: x.organizer, count: x.count }))} />
            <Breakdown
              title="Attendance"
              rows={Object.entries(r.attendance).map(([k, count]) => ({ label: ATTENDANCE_LABEL[k] ?? k, count }))}
            />
          </div>

          <section className="rounded-card border border-line bg-surface p-4 shadow-sm">
            <h2 className="mb-3 text-sm font-semibold text-ink">Completed meetings with missing minutes</h2>
            {r.missing_minutes.length === 0 ? (
              <p className="text-xs text-muted">None. Every completed meeting has minutes.</p>
            ) : (
              <ul className="divide-y divide-gray-100">
                {r.missing_minutes.map((m) => (
                  <li key={m.id} className="flex items-center justify-between py-2 text-sm">
                    <Link href={`/dashboard/meetings/${m.id}`} className="font-medium text-ink hover:underline">{m.title}</Link>
                    <span className="text-xs text-muted">{fmtStamp(m.start_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  );
}
