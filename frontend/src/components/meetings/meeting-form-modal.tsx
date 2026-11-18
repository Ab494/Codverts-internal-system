"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { Modal } from "@/components/ui/modal";
import { useCan } from "@/lib/use-can";
import { apiErrorText } from "@/lib/projects-api";
import { createMeeting, fetchLookups, updateMeeting, type Meeting } from "@/lib/meetings-api";
import {
  DEFAULT_ZONE, MEETING_TYPES, PRIORITIES, isoToZoned, timeZones, zonedToIso,
} from "@/lib/meeting-ui";

const INPUT =
  "mt-1 w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none";
const GHOST = "rounded-md border border-gray-300 px-4 py-2 text-sm text-gray-700 hover:bg-gray-100";
const PRIMARY =
  "rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-800 disabled:opacity-50";

function useRefreshMeetings() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: ["meetings"] });
    qc.invalidateQueries({ queryKey: ["meeting"] });
    qc.invalidateQueries({ queryKey: ["meetings-stats"] });
  };
}

export function MeetingFormModal({
  meeting,
  onClose,
  onSaved,
}: {
  meeting?: Meeting;
  onClose: () => void;
  onSaved?: (m: Meeting) => void;
}) {
  const refresh = useRefreshMeetings();
  const { can } = useCan();
  const { data: lookups } = useQuery({ queryKey: ["meeting-lookups"], queryFn: fetchLookups });

  const tz0 = meeting?.timezone ?? DEFAULT_ZONE;
  const s0 = meeting ? isoToZoned(meeting.start_at, tz0) : null;
  const e0 = meeting ? isoToZoned(meeting.end_at, tz0) : null;

  const [title, setTitle] = useState(meeting?.title ?? "");
  const [description, setDescription] = useState(meeting?.description ?? "");
  const [type, setType] = useState(meeting?.meeting_type ?? "internal");
  const [priority, setPriority] = useState(meeting?.priority ?? "medium");
  const [date, setDate] = useState(s0?.date ?? "");
  const [start, setStart] = useState(s0?.time ?? "09:00");
  const [end, setEnd] = useState(e0?.time ?? "10:00");
  const [zone, setZone] = useState(tz0);
  const [location, setLocation] = useState(meeting?.location ?? "");
  const [url, setUrl] = useState(meeting?.online_url ?? "");
  const [organizer, setOrganizer] = useState(meeting ? String(meeting.organizer) : "");
  const [department, setDepartment] = useState(meeting?.department ? String(meeting.department) : "");
  const [projectIds, setProjectIds] = useState<number[]>(meeting?.projects ?? []);
  const [invitees, setInvitees] = useState<Record<number, "required" | "optional">>({});
  const [peopleSearch, setPeopleSearch] = useState("");
  const [agenda, setAgenda] = useState<{ title: string; minutes: string }[]>([]);
  const [localError, setLocalError] = useState("");

  const people = (lookups?.users ?? []).filter((u) =>
    `${u.name} ${u.job_title} ${u.department}`.toLowerCase().includes(peopleSearch.toLowerCase()),
  );

  const save = useMutation({
    mutationFn: () => {
      const payload: Record<string, unknown> = {
        title,
        description,
        meeting_type: type,
        priority,
        timezone: zone,
        start_at: zonedToIso(date, start, zone),
        end_at: zonedToIso(date, end, zone),
        location,
        online_url: url,
        department: department ? Number(department) : null,
        projects: projectIds,
      };
      if (organizer && can("meetings.edit_all")) payload.organizer = Number(organizer);
      if (!meeting) {
        payload.invitees = Object.entries(invitees).map(([id, t]) => ({ user: Number(id), attendance_type: t }));
        payload.agenda = agenda
          .filter((a) => a.title.trim())
          .map((a) => ({ title: a.title.trim(), duration_minutes: a.minutes ? Number(a.minutes) : null }));
      }
      return meeting ? updateMeeting(meeting.id, payload) : createMeeting(payload);
    },
    onSuccess: (m) => {
      refresh();
      onSaved?.(m);
      onClose();
    },
  });

  function submit(e: React.FormEvent) {
    e.preventDefault();
    setLocalError("");
    if (!date) return setLocalError("Pick a meeting date.");
    if (end <= start) return setLocalError("The end time must be after the start time.");
    save.mutate();
  }

  const error = localError || (save.isError ? apiErrorText(save.error) : "");

  return (
    <Modal
      size="lg"
      title={meeting ? "Edit meeting" : "New meeting"}
      onClose={onClose}
      footer={
        <>
          <button type="button" onClick={onClose} className={GHOST}>
            Cancel
          </button>
          <button type="submit" form="meeting-form" disabled={save.isPending} className={PRIMARY}>
            {save.isPending ? "Saving…" : meeting ? "Save changes" : "Create meeting"}
          </button>
        </>
      }
    >
      <form id="meeting-form" onSubmit={submit} className="space-y-3 text-sm">
        <label className="block">
          <span className="text-gray-600">Title</span>
          <input required value={title} onChange={(e) => setTitle(e.target.value)} className={INPUT} />
        </label>
        <label className="block">
          <span className="text-gray-600">Description</span>
          <textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} className={INPUT} />
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="text-gray-600">Type</span>
            <select value={type} onChange={(e) => setType(e.target.value)} className={INPUT}>
              {MEETING_TYPES.map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="text-gray-600">Priority</span>
            <select value={priority} onChange={(e) => setPriority(e.target.value)} className={INPUT}>
              {PRIORITIES.map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </select>
          </label>
        </div>

        <div className="grid gap-3 sm:grid-cols-4">
          <label className="block sm:col-span-2">
            <span className="text-gray-600">Date</span>
            <input required type="date" value={date} onChange={(e) => setDate(e.target.value)} className={INPUT} />
          </label>
          <label className="block">
            <span className="text-gray-600">Start</span>
            <input required type="time" value={start} onChange={(e) => setStart(e.target.value)} className={INPUT} />
          </label>
          <label className="block">
            <span className="text-gray-600">End</span>
            <input required type="time" value={end} onChange={(e) => setEnd(e.target.value)} className={INPUT} />
          </label>
        </div>
        <label className="block">
          <span className="text-gray-600">Time zone</span>
          <select value={zone} onChange={(e) => setZone(e.target.value)} className={INPUT}>
            {timeZones().map((z) => (
              <option key={z} value={z}>{z}</option>
            ))}
          </select>
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="text-gray-600">Location (physical)</span>
            <input value={location} onChange={(e) => setLocation(e.target.value)} className={INPUT} />
          </label>
          <label className="block">
            <span className="text-gray-600">Online meeting URL</span>
            <input type="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://" className={INPUT} />
          </label>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          {can("meetings.edit_all") && (
            <label className="block">
              <span className="text-gray-600">Organizer</span>
              <select value={organizer} onChange={(e) => setOrganizer(e.target.value)} className={INPUT}>
                <option value="">{meeting ? "Keep current" : "Me"}</option>
                {lookups?.users.map((u) => (
                  <option key={u.id} value={u.id}>{u.name}</option>
                ))}
              </select>
            </label>
          )}
          <label className="block">
            <span className="text-gray-600">Organizing department</span>
            <select value={department} onChange={(e) => setDepartment(e.target.value)} className={INPUT}>
              <option value="">None</option>
              {lookups?.departments.map((d) => (
                <option key={d.id} value={d.id}>{d.name}</option>
              ))}
            </select>
          </label>
        </div>

        {lookups && lookups.projects.length > 0 && (
          <fieldset>
            <legend className="text-gray-600">Related projects (optional)</legend>
            <div className="mt-1 grid max-h-28 gap-1 overflow-y-auto rounded-md border border-gray-200 p-2 sm:grid-cols-2">
              {lookups.projects.map((p) => (
                <label key={p.id} className="flex items-center gap-2 text-gray-800">
                  <input
                    type="checkbox"
                    checked={projectIds.includes(p.id)}
                    onChange={(e) =>
                      setProjectIds((ids) => (e.target.checked ? [...ids, p.id] : ids.filter((i) => i !== p.id)))
                    }
                  />
                  {p.name}
                </label>
              ))}
            </div>
          </fieldset>
        )}

        {!meeting ? (
          <>
            <fieldset>
              <legend className="text-gray-600">Attendees ({Object.keys(invitees).length} selected)</legend>
              <input
                value={peopleSearch}
                onChange={(e) => setPeopleSearch(e.target.value)}
                placeholder="Search people…"
                className={INPUT}
              />
              <div className="mt-1 max-h-44 overflow-y-auto rounded-md border border-gray-200 p-1">
                {people.map((u) => {
                  const picked = invitees[u.id];
                  return (
                    <div key={u.id} className="flex items-center gap-2 rounded px-2 py-1 hover:bg-gray-50">
                      <input
                        type="checkbox"
                        checked={!!picked}
                        onChange={(e) =>
                          setInvitees((cur) => {
                            const next = { ...cur };
                            if (e.target.checked) next[u.id] = "required";
                            else delete next[u.id];
                            return next;
                          })
                        }
                      />
                      <span className="min-w-0 flex-1 truncate text-gray-900">
                        {u.name}
                        {u.job_title && <span className="text-xs text-muted"> · {u.job_title}</span>}
                      </span>
                      {picked && (
                        <select
                          value={picked}
                          onChange={(e) =>
                            setInvitees((cur) => ({ ...cur, [u.id]: e.target.value as "required" | "optional" }))
                          }
                          className="rounded border border-gray-300 bg-white px-1 py-0.5 text-xs"
                        >
                          <option value="required">Required</option>
                          <option value="optional">Optional</option>
                        </select>
                      )}
                    </div>
                  );
                })}
                {people.length === 0 && <p className="p-2 text-xs text-muted">No people match.</p>}
              </div>
            </fieldset>

            <fieldset>
              <legend className="text-gray-600">Agenda</legend>
              <div className="mt-1 space-y-2">
                {agenda.map((a, i) => (
                  <div key={i} className="flex items-center gap-2">
                    <input
                      value={a.title}
                      onChange={(e) => setAgenda((rows) => rows.map((r, j) => (j === i ? { ...r, title: e.target.value } : r)))}
                      placeholder={`Agenda item ${i + 1}`}
                      className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900"
                    />
                    <input
                      type="number"
                      min={1}
                      value={a.minutes}
                      onChange={(e) => setAgenda((rows) => rows.map((r, j) => (j === i ? { ...r, minutes: e.target.value } : r)))}
                      placeholder="min"
                      className="w-20 rounded-md border border-gray-300 bg-white px-2 py-2 text-sm text-gray-900"
                    />
                    <button
                      type="button"
                      aria-label="Remove agenda item"
                      onClick={() => setAgenda((rows) => rows.filter((_, j) => j !== i))}
                      className="rounded p-1 text-gray-500 hover:bg-gray-100"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                ))}
                <button
                  type="button"
                  onClick={() => setAgenda((rows) => [...rows, { title: "", minutes: "" }])}
                  className="flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline"
                >
                  <Plus className="h-3.5 w-3.5" /> Add agenda item
                </button>
              </div>
            </fieldset>
          </>
        ) : (
          <p className="rounded-md bg-gray-50 p-3 text-xs text-muted">
            Manage attendees and the agenda from the meeting page.
          </p>
        )}

        {error && <p className="text-xs text-red-600">{error}</p>}
      </form>
    </Modal>
  );
}

export function RescheduleModal({ meeting, onClose }: { meeting: Meeting; onClose: () => void }) {
  const refresh = useRefreshMeetings();
  const s0 = isoToZoned(meeting.start_at, meeting.timezone);
  const e0 = isoToZoned(meeting.end_at, meeting.timezone);
  const [date, setDate] = useState(s0.date);
  const [start, setStart] = useState(s0.time);
  const [end, setEnd] = useState(e0.time);
  const [zone, setZone] = useState(meeting.timezone);
  const [localError, setLocalError] = useState("");

  const save = useMutation({
    mutationFn: () =>
      updateMeeting(meeting.id, {
        timezone: zone,
        start_at: zonedToIso(date, start, zone),
        end_at: zonedToIso(date, end, zone),
      }),
    onSuccess: () => {
      refresh();
      onClose();
    },
  });

  function submit(e: React.FormEvent) {
    e.preventDefault();
    setLocalError("");
    if (end <= start) return setLocalError("The end time must be after the start time.");
    save.mutate();
  }
  const error = localError || (save.isError ? apiErrorText(save.error) : "");

  return (
    <Modal
      title={`Reschedule: ${meeting.title}`}
      onClose={onClose}
      footer={
        <>
          <button type="button" onClick={onClose} className={GHOST}>Cancel</button>
          <button type="submit" form="reschedule-form" disabled={save.isPending} className={PRIMARY}>
            {save.isPending ? "Saving…" : "Reschedule"}
          </button>
        </>
      }
    >
      <form id="reschedule-form" onSubmit={submit} className="space-y-3 text-sm">
        <label className="block">
          <span className="text-gray-600">Date</span>
          <input required type="date" value={date} onChange={(e) => setDate(e.target.value)} className={INPUT} />
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label className="block">
            <span className="text-gray-600">Start</span>
            <input required type="time" value={start} onChange={(e) => setStart(e.target.value)} className={INPUT} />
          </label>
          <label className="block">
            <span className="text-gray-600">End</span>
            <input required type="time" value={end} onChange={(e) => setEnd(e.target.value)} className={INPUT} />
          </label>
        </div>
        <label className="block">
          <span className="text-gray-600">Time zone</span>
          <select value={zone} onChange={(e) => setZone(e.target.value)} className={INPUT}>
            {timeZones().map((z) => (
              <option key={z} value={z}>{z}</option>
            ))}
          </select>
        </label>
        {error && <p className="text-xs text-red-600">{error}</p>}
      </form>
    </Modal>
  );
}
