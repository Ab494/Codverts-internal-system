"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { fetchMeetings } from "@/lib/meetings-api";
import { TYPE_LABEL, fmtDate, fmtTime } from "@/lib/meeting-ui";
import { MeetingStatusBadge } from "./meeting-badges";

/** A summary of the meetings linked to one project, with links to the full meeting pages. */
export function ProjectMeetings({ projectId }: { projectId: number }) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["meetings", "project", projectId],
    queryFn: () => fetchMeetings({ project: projectId, ordering: "-start_at" }),
    retry: false,
  });

  if (isLoading) return <p className="text-sm text-muted">Loading meetings…</p>;
  if (isError || !data) return <p className="text-sm text-muted">Meetings are not available for your role.</p>;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted">
          {data.count} meeting{data.count === 1 ? "" : "s"} linked to this project
        </p>
        <Link href="/dashboard/meetings" className="text-xs font-medium text-brand-700 hover:underline">
          Open Meetings
        </Link>
      </div>
      {data.results.length === 0 ? (
        <p className="rounded-card border border-line bg-surface p-6 text-sm text-muted">No meetings linked yet.</p>
      ) : (
        <ul className="divide-y divide-gray-100 rounded-card border border-line bg-surface">
          {data.results.slice(0, 8).map((m) => (
            <li key={m.id} className="flex flex-wrap items-center justify-between gap-2 p-3">
              <Link href={`/dashboard/meetings/${m.id}`} className="min-w-0 hover:underline">
                <p className="truncate text-sm font-medium text-ink">{m.title}</p>
                <p className="text-xs text-muted">
                  {fmtDate(m.start_at, m.timezone)} · {fmtTime(m.start_at, m.timezone)} ·{" "}
                  {TYPE_LABEL[m.meeting_type] ?? m.meeting_type} · {m.organizer_name}
                </p>
              </Link>
              <MeetingStatusBadge status={m.status} />
            </li>
          ))}
        </ul>
      )}
      {data.count > 8 && <p className="text-xs text-muted">Showing the latest 8 of {data.count}.</p>}
    </div>
  );
}
