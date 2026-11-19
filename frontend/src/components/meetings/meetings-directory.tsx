"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { Can } from "@/components/can";
import { DataTable, type Column } from "@/components/ui/data-table";
import { PageHeader } from "@/components/ui/page-header";
import { apiErrorText } from "@/lib/projects-api";
import { useDebounced } from "@/lib/use-debounced";
import { cancelMeeting, deleteMeeting, fetchLookups, fetchMeetings, type Meeting } from "@/lib/meetings-api";
import { MEETING_STATUSES, MEETING_TYPES, TYPE_LABEL, fmtDate, fmtTime } from "@/lib/meeting-ui";
import { MeetingStatusBadge } from "./meeting-badges";
import { ConfirmModal } from "./confirm-modal";
import { MeetingFormModal, RescheduleModal } from "./meeting-form-modal";

type Scope = "" | "upcoming" | "today" | "past";
type Dialog =
  | { kind: "create" }
  | { kind: "edit" | "reschedule" | "cancel" | "delete"; meeting: Meeting }
  | null;

const SELECT = "rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900";
const LINK = "text-xs font-medium text-brand-700 hover:underline";
const SORTS: [string, string][] = [
  ["start_at", "Date"],
  ["title", "Title"],
  ["status", "Status"],
  ["meeting_type", "Type"],
  ["created_at", "Created"],
];
const PAGE_SIZE = 25;

export function MeetingsDirectory({
  title,
  description,
  scope: fixedScope,
  mine,
  needsMinutes,
  defaultOrdering = "-start_at",
  top,
  scopeTabs,
  showRole,
  allowCreate = false,
}: {
  title: string;
  description?: string;
  scope?: Exclude<Scope, "">;
  mine?: boolean;
  needsMinutes?: boolean;
  defaultOrdering?: string;
  top?: React.ReactNode;
  scopeTabs?: boolean;
  showRole?: boolean;
  allowCreate?: boolean;
}) {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const debounced = useDebounced(search);
  const [status, setStatus] = useState("");
  const [type, setType] = useState("");
  const [organizer, setOrganizer] = useState("");
  const [attendee, setAttendee] = useState("");
  const [department, setDepartment] = useState("");
  const [project, setProject] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [role, setRole] = useState("");
  const [scopeTab, setScopeTab] = useState<Scope>("");
  const [sortKey, setSortKey] = useState(defaultOrdering.replace(/^-/, ""));
  const [desc, setDesc] = useState(defaultOrdering.startsWith("-"));
  const [page, setPage] = useState(1);
  const [dialog, setDialog] = useState<Dialog>(null);

  const scope = fixedScope ?? scopeTab;
  const change = (fn: () => void) => {
    fn();
    setPage(1);
  };

  const params = useMemo(
    () => ({
      search: debounced,
      status,
      meeting_type: type,
      organizer,
      attendee,
      department,
      project,
      date_from: dateFrom,
      date_to: dateTo,
      role,
      scope,
      mine: mine ? "1" : undefined,
      needs_minutes: needsMinutes ? "1" : undefined,
      ordering: `${desc ? "-" : ""}${sortKey}`,
      page,
    }),
    [debounced, status, type, organizer, attendee, department, project, dateFrom, dateTo, role, scope, mine, needsMinutes, desc, sortKey, page],
  );

  const { data, isLoading, isError } = useQuery({
    queryKey: ["meetings", "directory", params],
    queryFn: () => fetchMeetings(params),
    placeholderData: keepPreviousData,
  });
  const { data: lookups } = useQuery({ queryKey: ["meeting-lookups"], queryFn: fetchLookups });

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["meetings"] });
    qc.invalidateQueries({ queryKey: ["meetings-stats"] });
  };
  const cancel = useMutation({
    mutationFn: (v: { id: number; reason: string }) => cancelMeeting(v.id, v.reason),
    onSuccess: () => {
      refresh();
      setDialog(null);
    },
  });
  const remove = useMutation({
    mutationFn: (id: number) => deleteMeeting(id),
    onSuccess: () => {
      refresh();
      setDialog(null);
    },
  });

  const columns: Column<Meeting>[] = [
    {
      header: "Meeting Title",
      cell: (m) => (
        <Link href={`/dashboard/meetings/${m.id}`} className="font-medium text-ink hover:underline">
          {m.title}
        </Link>
      ),
    },
    { header: "Type", cell: (m) => TYPE_LABEL[m.meeting_type] ?? m.meeting_type },
    { header: "Date", cell: (m) => fmtDate(m.start_at, m.timezone) },
    { header: "Start Time", cell: (m) => fmtTime(m.start_at, m.timezone) },
    { header: "End Time", cell: (m) => fmtTime(m.end_at, m.timezone) },
    { header: "Organizer", cell: (m) => m.organizer_name },
    { header: "Attendees", cell: (m) => m.attendees.length },
    {
      header: "Related Project",
      cell: (m) => (m.project_list.length ? m.project_list.map((p) => p.name).join(", ") : "—"),
    },
    { header: "Status", cell: (m) => <MeetingStatusBadge status={m.status} /> },
    {
      header: "Actions",
      cell: (m) => (
        <div className="flex flex-wrap gap-x-3 gap-y-1">
          <Link href={`/dashboard/meetings/${m.id}`} className={LINK}>View</Link>
          {m.can_edit && m.status !== "cancelled" && (
            <button type="button" className={LINK} onClick={() => setDialog({ kind: "edit", meeting: m })}>Edit</button>
          )}
          {m.can_edit && m.status === "scheduled" && (
            <button type="button" className={LINK} onClick={() => setDialog({ kind: "reschedule", meeting: m })}>
              Reschedule
            </button>
          )}
          {m.can_cancel && (
            <button type="button" className={LINK} onClick={() => setDialog({ kind: "cancel", meeting: m })}>Cancel</button>
          )}
          {m.can_delete && (
            <button
              type="button"
              className="text-xs font-medium text-red-600 hover:underline"
              onClick={() => setDialog({ kind: "delete", meeting: m })}
            >
              Delete
            </button>
          )}
        </div>
      ),
    },
  ];

  const pages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1;

  return (
    <div className="p-6">
      <PageHeader
        title={title}
        description={description}
        actions={
          allowCreate && (
          <Can code="meetings.add_meeting">
            <button
              type="button"
              onClick={() => setDialog({ kind: "create" })}
              className="flex items-center gap-1.5 rounded-control bg-ink px-3 py-2 text-sm font-medium text-white hover:opacity-90"
            >
              <Plus className="h-4 w-4" aria-hidden="true" /> New meeting
            </button>
          </Can>
          )
        }
      />

      {top && <div className="mb-6">{top}</div>}

      {scopeTabs && (
        <div className="mb-3 flex w-fit overflow-hidden rounded-md border border-gray-300">
          {(
            [
              ["", "All"],
              ["upcoming", "Upcoming"],
              ["today", "Today"],
              ["past", "Past"],
            ] as [Scope, string][]
          ).map(([k, label]) => (
            <button
              key={k || "all"}
              type="button"
              aria-pressed={scopeTab === k}
              onClick={() => change(() => setScopeTab(k))}
              className={`px-3 py-2 text-sm ${scopeTab === k ? "bg-gray-900 text-white" : "bg-white text-gray-700 hover:bg-gray-50"}`}
            >
              {label}
            </button>
          ))}
        </div>
      )}

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div className="relative">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-gray-400" aria-hidden="true" />
          <input
            value={search}
            onChange={(e) => change(() => setSearch(e.target.value))}
            placeholder="Search meetings…"
            className={`${SELECT} pl-9`}
          />
        </div>
        <select value={status} onChange={(e) => change(() => setStatus(e.target.value))} className={SELECT}>
          <option value="">All statuses</option>
          {MEETING_STATUSES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select value={type} onChange={(e) => change(() => setType(e.target.value))} className={SELECT}>
          <option value="">All types</option>
          {MEETING_TYPES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select value={organizer} onChange={(e) => change(() => setOrganizer(e.target.value))} className={SELECT}>
          <option value="">Any organizer</option>
          {lookups?.users.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
        </select>
        <select value={attendee} onChange={(e) => change(() => setAttendee(e.target.value))} className={SELECT}>
          <option value="">Any attendee</option>
          {lookups?.users.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
        </select>
        <select value={department} onChange={(e) => change(() => setDepartment(e.target.value))} className={SELECT}>
          <option value="">All departments</option>
          {lookups?.departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
        {lookups && lookups.projects.length > 0 && (
          <select value={project} onChange={(e) => change(() => setProject(e.target.value))} className={SELECT}>
            <option value="">Any project</option>
            {lookups.projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        )}
        {showRole && (
          <select value={role} onChange={(e) => change(() => setRole(e.target.value))} className={SELECT}>
            <option value="">Any role</option>
            <option value="organizer">I organize</option>
            <option value="required">I am required</option>
            <option value="optional">I am optional</option>
          </select>
        )}
        <label className="flex items-center gap-1.5 text-sm text-muted">
          From
          <input type="date" value={dateFrom} onChange={(e) => change(() => setDateFrom(e.target.value))} className={SELECT} />
        </label>
        <label className="flex items-center gap-1.5 text-sm text-muted">
          To
          <input type="date" value={dateTo} onChange={(e) => change(() => setDateTo(e.target.value))} className={SELECT} />
        </label>
        <label className="flex items-center gap-1.5 text-sm text-muted">
          Sort
          <select value={sortKey} onChange={(e) => change(() => setSortKey(e.target.value))} className={SELECT}>
            {SORTS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <button
            type="button"
            onClick={() => change(() => setDesc((d) => !d))}
            className="rounded-md border border-gray-300 bg-white px-2 py-2 text-sm text-gray-700 hover:bg-gray-50"
            aria-label="Toggle sort direction"
          >
            {desc ? "↓ Newest" : "↑ Oldest"}
          </button>
        </label>
      </div>

      <DataTable
        columns={columns}
        rows={data?.results}
        rowKey={(m) => m.id}
        isLoading={isLoading}
        isError={isError}
        emptyTitle="No meetings found"
        emptyDescription="Try changing the filters, or create a new meeting."
      />

      {data && data.count > PAGE_SIZE && (
        <div className="mt-4 flex items-center justify-between text-sm text-muted">
          <span>
            Page {page} of {pages} · {data.count} meetings
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
              className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-gray-700 hover:bg-gray-50 disabled:opacity-50"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={page >= pages}
              onClick={() => setPage((p) => p + 1)}
              className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-gray-700 hover:bg-gray-50 disabled:opacity-50"
            >
              Next
            </button>
          </div>
        </div>
      )}

      {dialog?.kind === "create" && <MeetingFormModal onClose={() => setDialog(null)} />}
      {dialog?.kind === "edit" && <MeetingFormModal meeting={dialog.meeting} onClose={() => setDialog(null)} />}
      {dialog?.kind === "reschedule" && <RescheduleModal meeting={dialog.meeting} onClose={() => setDialog(null)} />}
      {dialog?.kind === "cancel" && (
        <ConfirmModal
          title="Cancel meeting"
          message={`Cancel "${dialog.meeting.title}"? Everyone invited will be notified.`}
          confirmLabel="Cancel meeting"
          danger
          askReason
          pending={cancel.isPending}
          error={cancel.isError ? apiErrorText(cancel.error) : undefined}
          onConfirm={(reason) => cancel.mutate({ id: dialog.meeting.id, reason })}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog?.kind === "delete" && (
        <ConfirmModal
          title="Delete meeting"
          message={`Permanently delete "${dialog.meeting.title}", with its minutes and documents? This can't be undone.`}
          confirmLabel="Delete"
          danger
          pending={remove.isPending}
          error={remove.isError ? apiErrorText(remove.error) : undefined}
          onConfirm={() => remove.mutate(dialog.meeting.id)}
          onClose={() => setDialog(null)}
        />
      )}
    </div>
  );
}
