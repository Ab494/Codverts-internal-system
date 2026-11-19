"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { PageHeader } from "@/components/ui/page-header";
import { fetchAllMeetings, fetchLookups, fetchMeetings, type Meeting } from "@/lib/meetings-api";
import { MEETING_TYPES, TYPE_LABEL } from "@/lib/meeting-ui";
import { MeetingStatusBadge } from "./meeting-badges";

type View = "month" | "week" | "day" | "agenda";
type Kind = "upcoming" | "completed" | "cancelled" | "attention";

const VIEWS: [View, string][] = [
  ["month", "Month"],
  ["week", "Week"],
  ["day", "Day"],
  ["agenda", "Agenda"],
];
const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const SELECT = "rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900";

const CHIP: Record<Kind, string> = {
  upcoming: "border-blue-300 bg-blue-50 text-blue-900",
  completed: "border-green-300 bg-green-50 text-green-900",
  cancelled: "border-red-300 bg-red-50 text-red-800 line-through",
  attention: "border-amber-400 bg-amber-50 text-amber-900",
};
const BAR: Record<Kind, string> = {
  upcoming: "border-l-blue-500",
  completed: "border-l-green-500",
  cancelled: "border-l-red-500",
  attention: "border-l-amber-500",
};
const KIND_LABEL: Record<Kind, string> = {
  upcoming: "Upcoming",
  completed: "Completed",
  cancelled: "Cancelled",
  attention: "Needs attention",
};

const pad = (n: number) => String(n).padStart(2, "0");
const ymd = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const addDays = (d: Date, n: number) => {
  const x = new Date(d);
  x.setDate(x.getDate() + n);
  return x;
};
const startOfWeek = (d: Date) => {
  const x = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  x.setDate(x.getDate() - ((x.getDay() + 6) % 7));
  return x;
};
const hhmm = (iso: string) =>
  new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", hour12: false });

function buildDays(view: View, anchor: Date): Date[] {
  const base = new Date(anchor.getFullYear(), anchor.getMonth(), anchor.getDate());
  if (view === "day") return [base];
  if (view === "week") {
    const s = startOfWeek(base);
    return Array.from({ length: 7 }, (_, i) => addDays(s, i));
  }
  if (view === "agenda") return Array.from({ length: 30 }, (_, i) => addDays(base, i));
  const s = startOfWeek(new Date(base.getFullYear(), base.getMonth(), 1));
  return Array.from({ length: 42 }, (_, i) => addDays(s, i));
}

function rangeLabel(view: View, anchor: Date, days: Date[]) {
  const fmt = (d: Date, o: Intl.DateTimeFormatOptions) => d.toLocaleDateString("en-GB", o);
  if (view === "month") return fmt(anchor, { month: "long", year: "numeric" });
  if (view === "day") return fmt(anchor, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  return `${fmt(days[0], { day: "numeric", month: "short" })} – ${fmt(days[days.length - 1], {
    day: "numeric", month: "short", year: "numeric",
  })}`;
}

function shiftAnchor(view: View, anchor: Date, dir: 1 | -1) {
  if (view === "month") return new Date(anchor.getFullYear(), anchor.getMonth() + dir, 1);
  return addDays(anchor, dir * (view === "week" ? 7 : view === "day" ? 1 : 30));
}

function Chip({ m, kind }: { m: Meeting; kind: Kind }) {
  return (
    <Link
      href={`/dashboard/meetings/${m.id}`}
      title={`${m.title} · ${hhmm(m.start_at)}–${hhmm(m.end_at)} · ${KIND_LABEL[kind]}`}
      className={`block truncate rounded border px-1.5 py-0.5 text-xs hover:brightness-95 ${CHIP[kind]}`}
    >
      <span className="font-medium">{hhmm(m.start_at)}</span> {m.title}
    </Link>
  );
}

function Row({ m, kind }: { m: Meeting; kind: Kind }) {
  return (
    <li className={`rounded-card border border-l-4 border-line bg-surface p-3 ${BAR[kind]}`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <Link
            href={`/dashboard/meetings/${m.id}`}
            className={`text-sm font-medium text-ink hover:underline ${kind === "cancelled" ? "line-through" : ""}`}
          >
            {m.title}
          </Link>
          <p className="text-xs text-muted">
            {hhmm(m.start_at)}–{hhmm(m.end_at)} · {TYPE_LABEL[m.meeting_type] ?? m.meeting_type} · {m.organizer_name}
            {(m.location || m.online_url) && ` · ${m.location || "Online"}`}
          </p>
        </div>
        <MeetingStatusBadge status={m.status} />
      </div>
    </li>
  );
}

export function MeetingsCalendar() {
  const [view, setView] = useState<View>("month");
  const [anchor, setAnchor] = useState(() => new Date());
  const [organizer, setOrganizer] = useState("");
  const [attendee, setAttendee] = useState("");
  const [type, setType] = useState("");
  const [department, setDepartment] = useState("");

  const days = useMemo(() => buildDays(view, anchor), [view, anchor]);
  const from = ymd(days[0]);
  const to = ymd(days[days.length - 1]);

  const { data: meetings, isLoading, isError } = useQuery({
    queryKey: ["meetings", "calendar", { from, to, organizer, attendee, type, department }],
    queryFn: () =>
      fetchAllMeetings({
        date_from: from, date_to: to, organizer, attendee, meeting_type: type, department, ordering: "start_at",
      }),
  });
  const { data: lookups } = useQuery({ queryKey: ["meeting-lookups"], queryFn: fetchLookups });
  const needsMinutes = useQuery({
    queryKey: ["meetings", "needs-minutes-ids"],
    queryFn: () => fetchMeetings({ needs_minutes: "1" }),
  });
  const attention = useMemo(
    () => new Set((needsMinutes.data?.results ?? []).map((m) => m.id)),
    [needsMinutes.data],
  );

  function kindOf(m: Meeting): Kind {
    if (m.status === "cancelled") return "cancelled";
    if (m.status === "completed") return attention.has(m.id) ? "attention" : "completed";
    if (m.my_invitation_status === "pending" || new Date(m.end_at) < new Date()) return "attention";
    return "upcoming";
  }

  const byDay = useMemo(() => {
    const map = new Map<string, Meeting[]>();
    for (const m of meetings ?? []) {
      const key = ymd(new Date(m.start_at));
      map.set(key, [...(map.get(key) ?? []), m]);
    }
    return map;
  }, [meetings]);

  const today = ymd(new Date());
  const openDay = (d: Date) => {
    setAnchor(d);
    setView("day");
  };

  return (
    <div className="p-6">
      <PageHeader
        title="Meetings Calendar"
        description="Times are shown in your browser's time zone."
      />

      <div className="mb-3 flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-1">
          <button type="button" aria-label="Previous" onClick={() => setAnchor((a) => shiftAnchor(view, a, -1))} className="rounded-md border border-gray-300 bg-white p-2 text-gray-700 hover:bg-gray-50">
            <ChevronLeft className="h-4 w-4" />
          </button>
          <button type="button" onClick={() => setAnchor(new Date())} className="rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700 hover:bg-gray-50">
            Today
          </button>
          <button type="button" aria-label="Next" onClick={() => setAnchor((a) => shiftAnchor(view, a, 1))} className="rounded-md border border-gray-300 bg-white p-2 text-gray-700 hover:bg-gray-50">
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
        <h2 className="min-w-48 text-base font-semibold text-ink">{rangeLabel(view, anchor, days)}</h2>
        <div className="ml-auto flex overflow-hidden rounded-md border border-gray-300">
          {VIEWS.map(([k, label]) => (
            <button
              key={k}
              type="button"
              aria-pressed={view === k}
              onClick={() => setView(k)}
              className={`px-3 py-2 text-sm ${view === k ? "bg-gray-900 text-white" : "bg-white text-gray-700 hover:bg-gray-50"}`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-3">
        <select value={organizer} onChange={(e) => setOrganizer(e.target.value)} className={SELECT}>
          <option value="">Any organizer</option>
          {lookups?.users.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
        </select>
        <select value={attendee} onChange={(e) => setAttendee(e.target.value)} className={SELECT}>
          <option value="">Any attendee</option>
          {lookups?.users.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
        </select>
        <select value={type} onChange={(e) => setType(e.target.value)} className={SELECT}>
          <option value="">All types</option>
          {MEETING_TYPES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select value={department} onChange={(e) => setDepartment(e.target.value)} className={SELECT}>
          <option value="">All departments</option>
          {lookups?.departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
        <ul className="ml-auto flex flex-wrap gap-3 text-xs text-muted">
          {(Object.keys(KIND_LABEL) as Kind[]).map((k) => (
            <li key={k} className="flex items-center gap-1.5">
              <span className={`inline-block h-3 w-3 rounded border ${CHIP[k].replace("line-through", "")}`} />
              {KIND_LABEL[k]}
            </li>
          ))}
        </ul>
      </div>

      {isError && <p className="text-sm text-red-600">Could not load meetings. Try refreshing.</p>}
      {isLoading && <p className="text-sm text-muted">Loading meetings…</p>}

      {meetings && view === "month" && (
        <div className="overflow-x-auto">
          <div className="min-w-[720px] overflow-hidden rounded-card border border-line bg-surface">
            <div className="grid grid-cols-7 border-b border-line bg-gray-50 text-xs font-medium text-muted">
              {WEEKDAYS.map((d) => <div key={d} className="px-2 py-2">{d}</div>)}
            </div>
            <div className="grid grid-cols-7">
              {days.map((d) => {
                const key = ymd(d);
                const list = byDay.get(key) ?? [];
                const inMonth = d.getMonth() === anchor.getMonth();
                return (
                  <div key={key} className={`min-h-28 border-b border-r border-gray-100 p-1.5 ${inMonth ? "" : "bg-gray-50/70"}`}>
                    <button
                      type="button"
                      onClick={() => openDay(d)}
                      className={`mb-1 flex h-6 w-6 items-center justify-center rounded-full text-xs ${
                        key === today ? "bg-ink font-semibold text-white" : inMonth ? "text-ink hover:bg-gray-100" : "text-gray-400 hover:bg-gray-100"
                      }`}
                    >
                      {d.getDate()}
                    </button>
                    <div className="space-y-1">
                      {list.slice(0, 3).map((m) => <Chip key={m.id} m={m} kind={kindOf(m)} />)}
                      {list.length > 3 && (
                        <button type="button" onClick={() => openDay(d)} className="text-xs text-brand-700 hover:underline">
                          +{list.length - 3} more
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {meetings && view === "week" && (
        <div className="grid gap-3 md:grid-cols-7">
          {days.map((d, i) => {
            const key = ymd(d);
            const list = byDay.get(key) ?? [];
            return (
              <section key={key} className="rounded-card border border-line bg-surface p-2">
                <button type="button" onClick={() => openDay(d)} className={`mb-2 w-full text-left text-xs font-semibold ${key === today ? "text-brand-700" : "text-ink"}`}>
                  {WEEKDAYS[i]} {d.getDate()}
                </button>
                <div className="space-y-1">
                  {list.map((m) => <Chip key={m.id} m={m} kind={kindOf(m)} />)}
                  {list.length === 0 && <p className="text-xs text-muted">—</p>}
                </div>
              </section>
            );
          })}
        </div>
      )}

      {meetings && view === "day" && (
        <ul className="space-y-2">
          {(byDay.get(ymd(days[0])) ?? []).map((m) => <Row key={m.id} m={m} kind={kindOf(m)} />)}
          {(byDay.get(ymd(days[0])) ?? []).length === 0 && (
            <li className="rounded-card border border-line bg-surface p-6 text-sm text-muted">No meetings on this day.</li>
          )}
        </ul>
      )}

      {meetings && view === "agenda" && (
        <div className="space-y-4">
          {days.filter((d) => (byDay.get(ymd(d)) ?? []).length > 0).map((d) => (
            <section key={ymd(d)}>
              <h3 className="mb-2 text-sm font-semibold text-ink">
                {d.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })}
              </h3>
              <ul className="space-y-2">
                {(byDay.get(ymd(d)) ?? []).map((m) => <Row key={m.id} m={m} kind={kindOf(m)} />)}
              </ul>
            </section>
          ))}
          {meetings.length === 0 && (
            <p className="rounded-card border border-line bg-surface p-6 text-sm text-muted">No meetings in this period.</p>
          )}
        </div>
      )}

    </div>
  );
}
