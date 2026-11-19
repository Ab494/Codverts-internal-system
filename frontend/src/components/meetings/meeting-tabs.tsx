"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Download, Trash2 } from "lucide-react";
import { DataTable, type Column } from "@/components/ui/data-table";
import { Modal } from "@/components/ui/modal";
import { useCan } from "@/lib/use-can";
import { apiErrorText } from "@/lib/projects-api";
import { PRIORITY_LABEL, STATUS_LABEL, shortDate } from "@/lib/task-ui";
import {
  addAttendee, createActionItem, createAgendaItem, deleteAgendaItem, deleteAttachment, downloadAttachment,
  fetchActivity, fetchAttachments, fetchLookups, fetchMeetingActionItems, fetchMinutes, removeAttendee,
  reorderAgenda, saveMinutes, updateAgendaItem, updateAttendee, uploadAttachment,
  type ActionItem, type AgendaItem, type Meeting, type MeetingAttachment, type MeetingAttendee, type MeetingMinutes,
} from "@/lib/meetings-api";
import {
  ACCEPTED_FILES, ATTACHMENT_KINDS, ATTENDANCE_LABEL, ATTENDANCE_STATUSES, KIND_LABEL, PRIORITIES, fmtSize, fmtStamp,
} from "@/lib/meeting-ui";
import { InviteBadge } from "./meeting-badges";
import { ConfirmModal } from "./confirm-modal";

const INPUT =
  "mt-1 w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none";
const SMALL = "rounded-md border border-gray-300 bg-white px-2 py-1.5 text-sm text-gray-900";
const PRIMARY =
  "rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-800 disabled:opacity-50";
const GHOST = "rounded-md border border-gray-300 px-4 py-2 text-sm text-gray-700 hover:bg-gray-100";
const LINK = "text-xs font-medium text-brand-700 hover:underline";

export interface Prefill {
  title: string;
  description: string;
}

function useRefresh(meetingId: number) {
  const qc = useQueryClient();
  return () => {
    for (const key of [
      ["meeting", meetingId], ["meetings"], ["meetings-stats"], ["meeting-actions", meetingId],
      ["meeting-activity", meetingId], ["meeting-minutes", meetingId], ["meeting-files", meetingId],
      ["all-action-items"], ["tasks"],
    ]) {
      qc.invalidateQueries({ queryKey: key });
    }
  };
}

// ---------------------------------------------------------------- attendees
export function AttendeesTab({ meeting }: { meeting: Meeting }) {
  const { can } = useCan();
  const refresh = useRefresh(meeting.id);
  const manage = meeting.can_edit && can("meetings.manage_attendees");
  const { data: lookups } = useQuery({ queryKey: ["meeting-lookups"], queryFn: fetchLookups, enabled: manage });
  const [userId, setUserId] = useState("");
  const [type, setType] = useState("required");
  const [removing, setRemoving] = useState<MeetingAttendee | null>(null);

  const add = useMutation({
    mutationFn: () => addAttendee(meeting.id, Number(userId), type),
    onSuccess: () => {
      setUserId("");
      refresh();
    },
  });
  const patch = useMutation({
    mutationFn: (v: { user: number; attendance_status: string }) =>
      updateAttendee(meeting.id, v.user, { attendance_status: v.attendance_status }),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (user: number) => removeAttendee(meeting.id, user),
    onSuccess: () => {
      setRemoving(null);
      refresh();
    },
  });

  const invited = new Set(meeting.attendees.map((a) => a.user));
  const columns: Column<MeetingAttendee>[] = [
    { header: "Name", cell: (a) => <span className="font-medium text-ink">{a.user_name}</span> },
    { header: "Job title", cell: (a) => a.job_title || "—" },
    { header: "Department", cell: (a) => a.department || "—" },
    { header: "Attendance type", cell: (a) => (a.attendance_type === "required" ? "Required" : "Optional") },
    { header: "Invitation", cell: (a) => <InviteBadge status={a.invitation_status} /> },
    {
      header: "Attendance",
      cell: (a) =>
        manage ? (
          <select
            value={a.attendance_status}
            onChange={(e) => patch.mutate({ user: a.user, attendance_status: e.target.value })}
            className={SMALL}
          >
            {ATTENDANCE_STATUSES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        ) : (
          ATTENDANCE_LABEL[a.attendance_status]
        ),
    },
    ...(manage
      ? [{
          header: "",
          cell: (a: MeetingAttendee) => (
            <button type="button" aria-label={`Remove ${a.user_name}`} onClick={() => setRemoving(a)} className="text-gray-500 hover:text-red-600">
              <Trash2 className="h-4 w-4" />
            </button>
          ),
        }]
      : []),
  ];

  return (
    <div className="space-y-4">
      {manage && (
        <div className="flex flex-wrap items-end gap-2 rounded-card border border-line bg-surface p-3">
          <label className="text-sm">
            <span className="text-gray-600">Invite a person</span>
            <select value={userId} onChange={(e) => setUserId(e.target.value)} className={`${INPUT} min-w-52`}>
              <option value="">Select…</option>
              {lookups?.users.filter((u) => !invited.has(u.id)).map((u) => (
                <option key={u.id} value={u.id}>{u.name}</option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="text-gray-600">As</span>
            <select value={type} onChange={(e) => setType(e.target.value)} className={INPUT}>
              <option value="required">Required</option>
              <option value="optional">Optional</option>
            </select>
          </label>
          <button type="button" disabled={!userId || add.isPending} onClick={() => add.mutate()} className={PRIMARY}>
            Add
          </button>
          {add.isError && <p className="w-full text-xs text-red-600">{apiErrorText(add.error)}</p>}
        </div>
      )}
      <DataTable columns={columns} rows={meeting.attendees} rowKey={(a) => a.id} emptyTitle="No attendees invited yet" />
      {removing && (
        <ConfirmModal
          title="Remove attendee"
          message={`Remove ${removing.user_name} from this meeting?`}
          confirmLabel="Remove"
          danger
          pending={remove.isPending}
          error={remove.isError ? apiErrorText(remove.error) : undefined}
          onConfirm={() => remove.mutate(removing.user)}
          onClose={() => setRemoving(null)}
        />
      )}
    </div>
  );
}

// ------------------------------------------------------------------- agenda
export function AgendaTab({ meeting, onCreateAction }: { meeting: Meeting; onCreateAction: (p: Prefill) => void }) {
  const { can } = useCan();
  const refresh = useRefresh(meeting.id);
  const edit = meeting.can_edit;
  const [title, setTitle] = useState("");
  const [minutes, setMinutes] = useState("");
  const [removing, setRemoving] = useState<AgendaItem | null>(null);
  const [editing, setEditing] = useState<AgendaItem | null>(null);
  const items = meeting.agenda_items;

  const add = useMutation({
    mutationFn: () =>
      createAgendaItem({ meeting: meeting.id, title: title.trim(), duration_minutes: minutes ? Number(minutes) : null }),
    onSuccess: () => {
      setTitle("");
      setMinutes("");
      refresh();
    },
  });
  const toggle = useMutation({
    mutationFn: (i: AgendaItem) => updateAgendaItem(i.id, { is_completed: !i.is_completed }),
    onSuccess: refresh,
  });
  const move = useMutation({
    mutationFn: (order: number[]) => reorderAgenda(meeting.id, order),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: number) => deleteAgendaItem(id),
    onSuccess: () => {
      setRemoving(null);
      refresh();
    },
  });

  function shift(index: number, by: -1 | 1) {
    const ids = items.map((i) => i.id);
    const target = index + by;
    if (target < 0 || target >= ids.length) return;
    [ids[index], ids[target]] = [ids[target], ids[index]];
    move.mutate(ids);
  }

  const total = items.reduce((n, i) => n + (i.duration_minutes ?? 0), 0);

  return (
    <div className="space-y-4">
      {items.length === 0 ? (
        <p className="rounded-card border border-line bg-surface p-6 text-sm text-muted">No agenda items yet.</p>
      ) : (
        <ol className="divide-y divide-gray-100 rounded-card border border-line bg-surface">
          {items.map((i, idx) => (
            <li key={i.id} className="flex flex-wrap items-center gap-3 p-3">
              <input
                type="checkbox"
                checked={i.is_completed}
                disabled={!edit}
                onChange={() => toggle.mutate(i)}
                aria-label={`Mark "${i.title}" complete`}
              />
              <span className="w-6 text-sm text-muted">{idx + 1}.</span>
              <div className="min-w-0 flex-1">
                <p className={`text-sm font-medium ${i.is_completed ? "text-muted line-through" : "text-ink"}`}>{i.title}</p>
                {(i.description || i.presenter_name) && (
                  <p className="text-xs text-muted">
                    {i.presenter_name && `Presenter: ${i.presenter_name}`}
                    {i.presenter_name && i.description && " · "}
                    {i.description}
                  </p>
                )}
              </div>
              <span className="text-xs text-muted">{i.duration_minutes ? `${i.duration_minutes} min` : ""}</span>
              {can("meetings.manage_actions") && (
                <button type="button" className={LINK} onClick={() => onCreateAction({ title: i.title, description: i.description })}>
                  Create action item
                </button>
              )}
              {edit && (
                <span className="flex items-center gap-1">
                  <button type="button" aria-label="Edit agenda item" onClick={() => setEditing(i)} className="px-1 text-xs font-medium text-brand-700 hover:underline">
                    Edit
                  </button>
                  <button type="button" aria-label="Move up" disabled={idx === 0 || move.isPending} onClick={() => shift(idx, -1)} className="rounded p-1 text-gray-500 hover:bg-gray-100 disabled:opacity-30">
                    <ArrowUp className="h-4 w-4" />
                  </button>
                  <button type="button" aria-label="Move down" disabled={idx === items.length - 1 || move.isPending} onClick={() => shift(idx, 1)} className="rounded p-1 text-gray-500 hover:bg-gray-100 disabled:opacity-30">
                    <ArrowDown className="h-4 w-4" />
                  </button>
                  <button type="button" aria-label="Remove" onClick={() => setRemoving(i)} className="rounded p-1 text-gray-500 hover:text-red-600">
                    <Trash2 className="h-4 w-4" />
                  </button>
                </span>
              )}
            </li>
          ))}
        </ol>
      )}
      {total > 0 && <p className="text-xs text-muted">Planned time: {total} minutes</p>}

      {edit && (
        <div className="flex flex-wrap items-end gap-2 rounded-card border border-line bg-surface p-3">
          <label className="min-w-60 flex-1 text-sm">
            <span className="text-gray-600">New agenda item</span>
            <input value={title} onChange={(e) => setTitle(e.target.value)} className={INPUT} />
          </label>
          <label className="w-24 text-sm">
            <span className="text-gray-600">Minutes</span>
            <input type="number" min={1} value={minutes} onChange={(e) => setMinutes(e.target.value)} className={INPUT} />
          </label>
          <button type="button" disabled={!title.trim() || add.isPending} onClick={() => add.mutate()} className={PRIMARY}>
            Add
          </button>
          {add.isError && <p className="w-full text-xs text-red-600">{apiErrorText(add.error)}</p>}
        </div>
      )}

      {editing && <AgendaItemModal meeting={meeting} item={editing} onClose={() => setEditing(null)} />}
      {removing && (
        <ConfirmModal
          title="Remove agenda item"
          message={`Remove "${removing.title}" from the agenda?`}
          confirmLabel="Remove"
          danger
          pending={remove.isPending}
          error={remove.isError ? apiErrorText(remove.error) : undefined}
          onConfirm={() => remove.mutate(removing.id)}
          onClose={() => setRemoving(null)}
        />
      )}
    </div>
  );
}

// ------------------------------------------------------------------ minutes
const MINUTE_FIELDS: [keyof MeetingMinutes, string][] = [
  ["summary", "Discussion summary"],
  ["topics_discussed", "Topics discussed"],
  ["decisions", "Decisions made"],
  ["challenges", "Challenges raised"],
  ["recommendations", "Recommendations"],
  ["next_steps", "Next steps"],
];

function MinutesForm({
  meeting,
  initial,
  onCreateAction,
}: {
  meeting: Meeting;
  initial: MeetingMinutes;
  onCreateAction: (p: Prefill) => void;
}) {
  const { can } = useCan();
  const refresh = useRefresh(meeting.id);
  const editable = can("meetings.record_minutes") && meeting.status !== "cancelled";
  const [values, setValues] = useState<Record<string, string>>(
    Object.fromEntries(MINUTE_FIELDS.map(([k]) => [k, String(initial[k] ?? "")])),
  );
  const save = useMutation({
    mutationFn: () => saveMinutes(meeting.id, values),
    onSuccess: refresh,
  });

  return (
    <div className="space-y-4">
      {MINUTE_FIELDS.map(([key, label]) => (
        <div key={key} className="rounded-card border border-line bg-surface p-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-ink">{label}</h3>
            {can("meetings.manage_actions") && values[key]?.trim() && (key === "decisions" || key === "next_steps" || key === "recommendations") && (
              <button type="button" className={LINK} onClick={() => onCreateAction({ title: "", description: values[key] })}>
                Create action item
              </button>
            )}
          </div>
          {editable ? (
            <textarea
              rows={4}
              value={values[key]}
              onChange={(e) => setValues((v) => ({ ...v, [key]: e.target.value }))}
              className={INPUT}
            />
          ) : (
            <p className="mt-2 whitespace-pre-wrap text-sm text-gray-700">{values[key] || "—"}</p>
          )}
        </div>
      ))}
      <div className="flex items-center gap-3">
        {editable && (
          <button type="button" disabled={save.isPending} onClick={() => save.mutate()} className={PRIMARY}>
            {save.isPending ? "Saving…" : "Save minutes"}
          </button>
        )}
        {save.isSuccess && <span className="text-xs text-green-700">Saved.</span>}
        {save.isError && <span className="text-xs text-red-600">{apiErrorText(save.error)}</span>}
        {initial.updated_at && (
          <span className="text-xs text-muted">
            Last updated {fmtStamp(initial.updated_at)}
            {initial.updated_by_name && ` by ${initial.updated_by_name}`}
          </span>
        )}
      </div>
    </div>
  );
}

export function MinutesTab({ meeting, onCreateAction }: { meeting: Meeting; onCreateAction: (p: Prefill) => void }) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["meeting-minutes", meeting.id],
    queryFn: () => fetchMinutes(meeting.id),
  });
  if (isLoading) return <p className="text-sm text-muted">Loading minutes…</p>;
  if (isError || !data) return <p className="text-sm text-red-600">Could not load the minutes.</p>;
  return <MinutesForm key={data.updated_at ?? "new"} meeting={meeting} initial={data} onCreateAction={onCreateAction} />;
}

// ---------------------------------------------------------------- documents
export function DocumentsTab({ meeting }: { meeting: Meeting }) {
  const { can } = useCan();
  const refresh = useRefresh(meeting.id);
  const { data: files, isLoading } = useQuery({
    queryKey: ["meeting-files", meeting.id],
    queryFn: () => fetchAttachments(meeting.id),
  });
  const [title, setTitle] = useState("");
  const [kind, setKind] = useState("supporting");
  const fileRef = useRef<HTMLInputElement>(null);
  const [removing, setRemoving] = useState<MeetingAttachment | null>(null);

  const upload = useMutation({
    mutationFn: () => {
      const file = fileRef.current?.files?.[0];
      if (!file) throw new Error("Choose a file first.");
      const form = new FormData();
      form.append("meeting", String(meeting.id));
      form.append("title", title.trim() || file.name);
      form.append("kind", kind);
      form.append("file", file);
      return uploadAttachment(form);
    },
    onSuccess: () => {
      setTitle("");
      if (fileRef.current) fileRef.current.value = "";
      refresh();
    },
  });
  const remove = useMutation({
    mutationFn: (id: number) => deleteAttachment(id),
    onSuccess: () => {
      setRemoving(null);
      refresh();
    },
  });
  const download = useMutation({ mutationFn: (a: MeetingAttachment) => downloadAttachment(a) });

  const columns: Column<MeetingAttachment>[] = [
    { header: "Title", cell: (a) => <span className="font-medium text-ink">{a.title}</span> },
    { header: "Type", cell: (a) => KIND_LABEL[a.kind] ?? a.kind },
    { header: "File", cell: (a) => `${a.original_name} (${fmtSize(a.size)})` },
    { header: "Uploaded by", cell: (a) => a.uploaded_by_name || "—" },
    { header: "Uploaded", cell: (a) => fmtStamp(a.uploaded_at) },
    {
      header: "",
      cell: (a) => (
        <span className="flex items-center gap-3">
          <button type="button" aria-label={`Download ${a.title}`} onClick={() => download.mutate(a)} className="text-gray-600 hover:text-ink">
            <Download className="h-4 w-4" />
          </button>
          {can("meetings.upload_documents") && (
            <button type="button" aria-label={`Delete ${a.title}`} onClick={() => setRemoving(a)} className="text-gray-500 hover:text-red-600">
              <Trash2 className="h-4 w-4" />
            </button>
          )}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      {can("meetings.upload_documents") && (
        <div className="flex flex-wrap items-end gap-2 rounded-card border border-line bg-surface p-3">
          <label className="text-sm">
            <span className="text-gray-600">Title</span>
            <input value={title} onChange={(e) => setTitle(e.target.value)} className={INPUT} />
          </label>
          <label className="text-sm">
            <span className="text-gray-600">Kind</span>
            <select value={kind} onChange={(e) => setKind(e.target.value)} className={INPUT}>
              {ATTACHMENT_KINDS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label className="text-sm">
            <span className="text-gray-600">File (max 10 MB)</span>
            <input ref={fileRef} type="file" accept={ACCEPTED_FILES} className={INPUT} />
          </label>
          <button type="button" disabled={upload.isPending} onClick={() => upload.mutate()} className={PRIMARY}>
            {upload.isPending ? "Uploading…" : "Upload"}
          </button>
          {upload.isError && (
            <p className="w-full text-xs text-red-600">
              {upload.error instanceof Error && upload.error.message === "Choose a file first."
                ? upload.error.message
                : apiErrorText(upload.error)}
            </p>
          )}
        </div>
      )}
      {download.isError && <p className="text-xs text-red-600">Could not download that file.</p>}
      <DataTable columns={columns} rows={files} rowKey={(a) => a.id} isLoading={isLoading} emptyTitle="No documents uploaded" />
      {removing && (
        <ConfirmModal
          title="Delete document"
          message={`Delete "${removing.title}"?`}
          confirmLabel="Delete"
          danger
          pending={remove.isPending}
          error={remove.isError ? apiErrorText(remove.error) : undefined}
          onConfirm={() => remove.mutate(removing.id)}
          onClose={() => setRemoving(null)}
        />
      )}
    </div>
  );
}

// ------------------------------------------------------------- action items
export function ActionItemsTab({ meeting, onNew }: { meeting: Meeting; onNew: () => void }) {
  const { can } = useCan();
  const { data, isLoading } = useQuery({
    queryKey: ["meeting-actions", meeting.id],
    queryFn: () => fetchMeetingActionItems(meeting.id),
  });
  const columns: Column<ActionItem>[] = [
    { header: "Title", cell: (t) => <span className="font-medium text-ink">{t.title}</span> },
    { header: "Responsible", cell: (t) => t.assignee_name || "Unassigned" },
    { header: "Project", cell: (t) => t.project_name || "—" },
    {
      header: "Deadline",
      cell: (t) => (
        <span className={t.is_overdue ? "font-medium text-red-600" : undefined}>
          {shortDate(t.due_date)}
          {t.is_overdue && " · overdue"}
        </span>
      ),
    },
    { header: "Priority", cell: (t) => PRIORITY_LABEL[t.priority] ?? t.priority },
    { header: "Status", cell: (t) => STATUS_LABEL[t.status] ?? t.status },
    { header: "", cell: () => <Link href="/dashboard/tasks" className={LINK}>Open in Tasks</Link> },
  ];
  return (
    <div className="space-y-4">
      {can("meetings.manage_actions") && (
        <button type="button" onClick={onNew} className={PRIMARY}>
          New action item
        </button>
      )}
      <DataTable
        columns={columns}
        rows={data}
        rowKey={(t) => t.id}
        isLoading={isLoading}
        emptyTitle="No action items yet"
        emptyDescription="Action items are created as tasks, so they also appear in the Tasks module."
      />
    </div>
  );
}

export function ActionItemModal({
  meeting,
  prefill,
  onClose,
}: {
  meeting: Meeting;
  prefill?: Prefill;
  onClose: () => void;
}) {
  const refresh = useRefresh(meeting.id);
  const { data: lookups } = useQuery({ queryKey: ["meeting-lookups"], queryFn: fetchLookups });
  const [title, setTitle] = useState(prefill?.title ?? "");
  const [description, setDescription] = useState(prefill?.description ?? "");
  const [assignee, setAssignee] = useState("");
  const [project, setProject] = useState(meeting.projects.length === 1 ? String(meeting.projects[0]) : "");
  const [due, setDue] = useState("");
  const [priority, setPriority] = useState("medium");

  const create = useMutation({
    mutationFn: () =>
      createActionItem(meeting.id, {
        title: title.trim(),
        description,
        assignee: assignee ? Number(assignee) : null,
        project: project ? Number(project) : null,
        due_date: due || null,
        priority,
      }),
    onSuccess: () => {
      refresh();
      onClose();
    },
  });

  return (
    <Modal
      title="New action item"
      onClose={onClose}
      footer={
        <>
          <button type="button" onClick={onClose} className={GHOST}>Cancel</button>
          <button type="submit" form="action-form" disabled={create.isPending} className={PRIMARY}>
            {create.isPending ? "Creating…" : "Create action item"}
          </button>
        </>
      }
    >
      <form
        id="action-form"
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate();
        }}
        className="space-y-3 text-sm"
      >
        <label className="block">
          <span className="text-gray-600">Title</span>
          <input required value={title} onChange={(e) => setTitle(e.target.value)} className={INPUT} />
        </label>
        <label className="block">
          <span className="text-gray-600">Description</span>
          <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} className={INPUT} />
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="text-gray-600">Responsible person</span>
            <select value={assignee} onChange={(e) => setAssignee(e.target.value)} className={INPUT}>
              <option value="">Unassigned</option>
              {lookups?.users.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="text-gray-600">Deadline</span>
            <input type="date" value={due} onChange={(e) => setDue(e.target.value)} className={INPUT} />
          </label>
          <label className="block">
            <span className="text-gray-600">Priority</span>
            <select value={priority} onChange={(e) => setPriority(e.target.value)} className={INPUT}>
              {PRIORITIES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          {lookups && lookups.projects.length > 0 && (
            <label className="block">
              <span className="text-gray-600">Related project (optional)</span>
              <select value={project} onChange={(e) => setProject(e.target.value)} className={INPUT}>
                <option value="">None</option>
                {lookups.projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </label>
          )}
        </div>
        {create.isError && <p className="text-xs text-red-600">{apiErrorText(create.error)}</p>}
      </form>
    </Modal>
  );
}

// ----------------------------------------------------------------- activity
export function ActivityTab({ meeting }: { meeting: Meeting }) {
  const { data, isLoading } = useQuery({
    queryKey: ["meeting-activity", meeting.id],
    queryFn: () => fetchActivity(meeting.id),
  });
  if (isLoading) return <p className="text-sm text-muted">Loading…</p>;
  if (!data || data.length === 0) return <p className="text-sm text-muted">No activity recorded.</p>;
  return (
    <ul className="divide-y divide-gray-100 rounded-card border border-line bg-surface">
      {data.map((a) => (
        <li key={a.id} className="flex flex-wrap items-baseline justify-between gap-2 p-3">
          <div>
            <p className="text-sm text-ink">{a.summary}</p>
            <p className="text-xs text-muted">{a.actor_name || "System"}</p>
          </div>
          <span className="text-xs text-muted">{fmtStamp(a.created_at)}</span>
        </li>
      ))}
    </ul>
  );
}


export function AgendaItemModal({
  meeting,
  item,
  onClose,
}: {
  meeting: Meeting;
  item: AgendaItem;
  onClose: () => void;
}) {
  const refresh = useRefresh(meeting.id);
  const { data: lookups } = useQuery({ queryKey: ["meeting-lookups"], queryFn: fetchLookups });
  const [title, setTitle] = useState(item.title);
  const [description, setDescription] = useState(item.description);
  const [presenter, setPresenter] = useState(item.presenter ? String(item.presenter) : "");
  const [minutes, setMinutes] = useState(item.duration_minutes ? String(item.duration_minutes) : "");

  const save = useMutation({
    mutationFn: () =>
      updateAgendaItem(item.id, {
        title: title.trim(),
        description,
        presenter: presenter ? Number(presenter) : null,
        duration_minutes: minutes ? Number(minutes) : null,
      }),
    onSuccess: () => {
      refresh();
      onClose();
    },
  });

  return (
    <Modal
      title="Edit agenda item"
      onClose={onClose}
      footer={
        <>
          <button type="button" onClick={onClose} className={GHOST}>Cancel</button>
          <button type="submit" form="agenda-form" disabled={save.isPending || !title.trim()} className={PRIMARY}>
            {save.isPending ? "Saving…" : "Save"}
          </button>
        </>
      }
    >
      <form
        id="agenda-form"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
        className="space-y-3 text-sm"
      >
        <label className="block">
          <span className="text-gray-600">Title</span>
          <input required value={title} onChange={(e) => setTitle(e.target.value)} className={INPUT} />
        </label>
        <label className="block">
          <span className="text-gray-600">Description</span>
          <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} className={INPUT} />
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="text-gray-600">Presenter</span>
            <select value={presenter} onChange={(e) => setPresenter(e.target.value)} className={INPUT}>
              <option value="">None</option>
              {lookups?.users.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="text-gray-600">Estimated minutes</span>
            <input type="number" min={1} value={minutes} onChange={(e) => setMinutes(e.target.value)} className={INPUT} />
          </label>
        </div>
        {save.isError && <p className="text-xs text-red-600">{apiErrorText(save.error)}</p>}
      </form>
    </Modal>
  );
}
