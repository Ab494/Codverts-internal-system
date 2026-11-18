"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { MeetingFormModal, RescheduleModal } from "@/components/meetings/meeting-form-modal";
import { ConfirmModal } from "@/components/meetings/confirm-modal";
import { MeetingStatusBadge, PriorityBadge } from "@/components/meetings/meeting-badges";
import {
  ActionItemModal, ActionItemsTab, ActivityTab, AgendaTab, AttendeesTab, DocumentsTab, MinutesTab, type Prefill,
} from "@/components/meetings/meeting-tabs";
import { apiErrorText } from "@/lib/projects-api";
import { cancelMeeting, completeMeeting, deleteMeeting, fetchMeeting, respondToMeeting } from "@/lib/meetings-api";
import { TYPE_LABEL, fmtDate, fmtStamp, fmtTime } from "@/lib/meeting-ui";

const TABS = [
  ["overview", "Overview"],
  ["attendees", "Attendees"],
  ["agenda", "Agenda"],
  ["minutes", "Minutes"],
  ["documents", "Documents"],
  ["actions", "Action items"],
  ["activity", "Activity"],
] as const;
type Tab = (typeof TABS)[number][0];

type Dialog = "edit" | "reschedule" | "cancel" | "complete" | "delete" | null;

const BTN = "rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700 hover:bg-gray-50";

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wide text-muted">{label}</dt>
      <dd className="mt-0.5 text-sm text-ink">{children || "—"}</dd>
    </div>
  );
}

export default function MeetingDetailPage() {
  const params = useParams<{ id: string }>();
  const id = Number(params.id);
  const router = useRouter();
  const qc = useQueryClient();
  const [tab, setTab] = useState<Tab>("overview");
  const [dialog, setDialog] = useState<Dialog>(null);
  const [action, setAction] = useState<Prefill | null>(null);

  const { data: meeting, isLoading, isError } = useQuery({
    queryKey: ["meeting", id],
    queryFn: () => fetchMeeting(id),
    enabled: Number.isFinite(id),
  });

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["meeting", id] });
    qc.invalidateQueries({ queryKey: ["meetings"] });
    qc.invalidateQueries({ queryKey: ["meetings-stats"] });
    qc.invalidateQueries({ queryKey: ["meeting-activity", id] });
  };

  const respond = useMutation({
    mutationFn: (r: "accepted" | "declined") => respondToMeeting(id, r),
    onSuccess: refresh,
  });
  const cancel = useMutation({
    mutationFn: (reason: string) => cancelMeeting(id, reason),
    onSuccess: () => {
      refresh();
      setDialog(null);
    },
  });
  const complete = useMutation({
    mutationFn: () => completeMeeting(id),
    onSuccess: () => {
      refresh();
      setDialog(null);
    },
  });
  const remove = useMutation({
    mutationFn: () => deleteMeeting(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["meetings"] });
      qc.invalidateQueries({ queryKey: ["meetings-stats"] });
      router.push("/dashboard/meetings");
    },
  });

  if (isLoading) return <p className="p-6 text-sm text-muted">Loading meeting…</p>;
  if (isError || !meeting) {
    return (
      <div className="p-6">
        <p className="text-sm text-red-600">This meeting was not found, or you don&rsquo;t have access to it.</p>
        <Link href="/dashboard/meetings" className="mt-2 inline-block text-sm text-brand-700 hover:underline">
          Back to meetings
        </Link>
      </div>
    );
  }

  const tz = meeting.timezone;
  const canRespond = meeting.status === "scheduled" && meeting.my_invitation_status !== "";

  return (
    <div className="space-y-5 p-6">
      <Link href="/dashboard/meetings" className="flex w-fit items-center gap-1 text-sm text-muted hover:text-ink">
        <ArrowLeft className="h-4 w-4" aria-hidden="true" /> All meetings
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink">{meeting.title}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <MeetingStatusBadge status={meeting.status} />
            <PriorityBadge priority={meeting.priority} />
            <span className="text-sm text-muted">{TYPE_LABEL[meeting.meeting_type]}</span>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {meeting.can_edit && meeting.status !== "cancelled" && (
            <button type="button" className={BTN} onClick={() => setDialog("edit")}>Edit</button>
          )}
          {meeting.can_edit && meeting.status === "scheduled" && (
            <>
              <button type="button" className={BTN} onClick={() => setDialog("reschedule")}>Reschedule</button>
              <button type="button" className={BTN} onClick={() => setDialog("complete")}>Mark completed</button>
            </>
          )}
          {meeting.can_cancel && (
            <button type="button" className={BTN} onClick={() => setDialog("cancel")}>Cancel meeting</button>
          )}
          {meeting.can_delete && (
            <button
              type="button"
              className="rounded-md border border-red-300 bg-white px-3 py-2 text-sm text-red-600 hover:bg-red-50"
              onClick={() => setDialog("delete")}
            >
              Delete
            </button>
          )}
        </div>
      </div>

      {canRespond && meeting.my_invitation_status === "pending" && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
          <span>You&rsquo;re invited to this meeting. Will you attend?</span>
          <span className="flex gap-2">
            <button type="button" disabled={respond.isPending} onClick={() => respond.mutate("accepted")} className="rounded-md bg-green-600 px-3 py-1.5 text-white hover:bg-green-700 disabled:opacity-50">
              Accept
            </button>
            <button type="button" disabled={respond.isPending} onClick={() => respond.mutate("declined")} className="rounded-md bg-red-600 px-3 py-1.5 text-white hover:bg-red-700 disabled:opacity-50">
              Decline
            </button>
          </span>
        </div>
      )}
      {canRespond && meeting.my_invitation_status !== "pending" && (
        <p className="text-sm text-muted">
          You {meeting.my_invitation_status} this invitation.{" "}
          <button
            type="button"
            className="text-brand-700 hover:underline"
            onClick={() => respond.mutate(meeting.my_invitation_status === "accepted" ? "declined" : "accepted")}
          >
            Change to {meeting.my_invitation_status === "accepted" ? "decline" : "accept"}
          </button>
        </p>
      )}
      {respond.isError && <p className="text-xs text-red-600">{apiErrorText(respond.error)}</p>}
      {meeting.status === "cancelled" && (
        <p className="rounded-card border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          Cancelled{meeting.cancelled_at && ` on ${fmtStamp(meeting.cancelled_at)}`}
          {meeting.cancelled_reason && `: ${meeting.cancelled_reason}`}
        </p>
      )}

      <div className="flex gap-1 overflow-x-auto border-b border-line" role="tablist">
        {TABS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={tab === key}
            onClick={() => setTab(key)}
            className={`whitespace-nowrap border-b-2 px-4 py-2 text-sm ${
              tab === key ? "border-ink font-semibold text-ink" : "border-transparent text-muted hover:text-ink"
            }`}
          >
            {label}
            {key === "attendees" && ` (${meeting.attendees.length})`}
            {key === "actions" && meeting.action_item_count > 0 && ` (${meeting.action_item_count})`}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <div className="space-y-5">
          {meeting.description && (
            <p className="whitespace-pre-wrap rounded-card border border-line bg-surface p-4 text-sm text-gray-700">
              {meeting.description}
            </p>
          )}
          <dl className="grid gap-4 rounded-card border border-line bg-surface p-4 sm:grid-cols-2 lg:grid-cols-3">
            <Field label="Date">{fmtDate(meeting.start_at, tz)}</Field>
            <Field label="Time">
              {fmtTime(meeting.start_at, tz)} – {fmtTime(meeting.end_at, tz)} ({tz})
            </Field>
            <Field label="Location">{meeting.location}</Field>
            <Field label="Online meeting">
              {meeting.online_url && (
                <a href={meeting.online_url} target="_blank" rel="noopener noreferrer" className="break-all text-brand-700 hover:underline">
                  {meeting.online_url}
                </a>
              )}
            </Field>
            <Field label="Organizer">{meeting.organizer_name}</Field>
            <Field label="Department">{meeting.department_name}</Field>
            <Field label="Related projects">
              {meeting.project_list.length > 0 &&
                meeting.project_list.map((p, i) => (
                  <span key={p.id}>
                    {i > 0 && ", "}
                    <Link href={`/dashboard/projects/${p.id}`} className="text-brand-700 hover:underline">
                      {p.name}
                    </Link>
                  </span>
                ))}
            </Field>
            <Field label="Created">{fmtStamp(meeting.created_at)}</Field>
            <Field label="Rescheduled">{meeting.reschedule_count > 0 ? `${meeting.reschedule_count} time(s)` : ""}</Field>
            <Field label="Completed">{meeting.completed_at ? fmtStamp(meeting.completed_at) : ""}</Field>
          </dl>
        </div>
      )}
      {tab === "attendees" && <AttendeesTab meeting={meeting} />}
      {tab === "agenda" && <AgendaTab meeting={meeting} onCreateAction={setAction} />}
      {tab === "minutes" && <MinutesTab meeting={meeting} onCreateAction={setAction} />}
      {tab === "documents" && <DocumentsTab meeting={meeting} />}
      {tab === "actions" && <ActionItemsTab meeting={meeting} onNew={() => setAction({ title: "", description: "" })} />}
      {tab === "activity" && <ActivityTab meeting={meeting} />}

      {action && <ActionItemModal meeting={meeting} prefill={action} onClose={() => setAction(null)} />}
      {dialog === "edit" && <MeetingFormModal meeting={meeting} onClose={() => setDialog(null)} />}
      {dialog === "reschedule" && <RescheduleModal meeting={meeting} onClose={() => setDialog(null)} />}
      {dialog === "cancel" && (
        <ConfirmModal
          title="Cancel meeting"
          message="Everyone invited will be notified that this meeting is cancelled."
          confirmLabel="Cancel meeting"
          danger
          askReason
          pending={cancel.isPending}
          error={cancel.isError ? apiErrorText(cancel.error) : undefined}
          onConfirm={(reason) => cancel.mutate(reason)}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === "complete" && (
        <ConfirmModal
          title="Mark as completed"
          message="Mark this meeting as completed? You can then record the minutes."
          confirmLabel="Mark completed"
          pending={complete.isPending}
          error={complete.isError ? apiErrorText(complete.error) : undefined}
          onConfirm={() => complete.mutate()}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === "delete" && (
        <ConfirmModal
          title="Delete meeting"
          message="Permanently delete this meeting, with its minutes and documents? This can't be undone."
          confirmLabel="Delete"
          danger
          pending={remove.isPending}
          error={remove.isError ? apiErrorText(remove.error) : undefined}
          onConfirm={() => remove.mutate()}
          onClose={() => setDialog(null)}
        />
      )}
    </div>
  );
}
