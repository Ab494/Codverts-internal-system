"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MeetingsDirectory } from "@/components/meetings/meetings-directory";
import { fetchAllActionItems, fetchMeetings, respondToMeeting } from "@/lib/meetings-api";
import { fmtDate, fmtTime } from "@/lib/meeting-ui";
import { shortDate } from "@/lib/task-ui";

function MineTop() {
  const qc = useQueryClient();
  const invites = useQuery({
    queryKey: ["meetings", "my-invitations"],
    queryFn: () => fetchMeetings({ invited: "pending", ordering: "start_at" }),
  });
  const actions = useQuery({
    queryKey: ["all-action-items", "mine-open"],
    queryFn: () => fetchAllActionItems({ mine: "1", open: "1" }),
  });
  const respond = useMutation({
    mutationFn: (v: { id: number; response: "accepted" | "declined" }) => respondToMeeting(v.id, v.response),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["meetings"] });
      qc.invalidateQueries({ queryKey: ["meetings-stats"] });
    },
  });

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <section className="rounded-card border border-line bg-surface p-4 shadow-sm">
        <h2 className="mb-3 text-sm font-semibold text-ink">Invitations awaiting your response</h2>
        {invites.isLoading ? (
          <p className="text-xs text-muted">Loading…</p>
        ) : !invites.data || invites.data.results.length === 0 ? (
          <p className="text-xs text-muted">No pending invitations.</p>
        ) : (
          <ul className="divide-y divide-gray-100">
            {invites.data.results.map((m) => (
              <li key={m.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <Link href={`/dashboard/meetings/${m.id}`} className="min-w-0 hover:underline">
                  <p className="truncate text-sm font-medium text-ink">{m.title}</p>
                  <p className="text-xs text-muted">
                    {fmtDate(m.start_at, m.timezone)} · {fmtTime(m.start_at, m.timezone)} · {m.organizer_name}
                  </p>
                </Link>
                <span className="flex gap-2">
                  <button type="button" disabled={respond.isPending} onClick={() => respond.mutate({ id: m.id, response: "accepted" })} className="rounded-md bg-green-600 px-2.5 py-1 text-xs text-white hover:bg-green-700 disabled:opacity-50">Accept</button>
                  <button type="button" disabled={respond.isPending} onClick={() => respond.mutate({ id: m.id, response: "declined" })} className="rounded-md bg-red-600 px-2.5 py-1 text-xs text-white hover:bg-red-700 disabled:opacity-50">Decline</button>
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="rounded-card border border-line bg-surface p-4 shadow-sm">
        <h2 className="mb-3 text-sm font-semibold text-ink">Your outstanding action items</h2>
        {actions.isLoading ? (
          <p className="text-xs text-muted">Loading…</p>
        ) : !actions.data || actions.data.results.length === 0 ? (
          <p className="text-xs text-muted">Nothing outstanding.</p>
        ) : (
          <ul className="divide-y divide-gray-100">
            {actions.data.results.slice(0, 6).map((t) => (
              <li key={t.id} className="py-2">
                <p className="truncate text-sm font-medium text-ink">{t.title}</p>
                <p className="text-xs text-muted">
                  <Link href={`/dashboard/meetings/${t.source_meeting}`} className="hover:underline">{t.source_meeting_title}</Link>
                  {" · "}due {shortDate(t.due_date)}
                  {t.is_overdue && <span className="font-medium text-red-600"> · overdue</span>}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

export default function MyMeetingsPage() {
  return (
    <MeetingsDirectory
      title="My Meetings"
      description="Meetings you organize or are invited to."
      mine
      scopeTabs
      showRole
      defaultOrdering="start_at"
      top={<MineTop />}
    />
  );
}
