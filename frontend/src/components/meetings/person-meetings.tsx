"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { fetchMeetings, fetchUserMeetingSummary, type Meeting } from "@/lib/meetings-api";
import { fmtDate, fmtTime } from "@/lib/meeting-ui";

function Figure({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="rounded-card border border-line bg-surface p-3">
      <div className="text-xl font-semibold text-ink">{value}</div>
      <div className="text-xs text-muted">{label}</div>
    </div>
  );
}

function Mini({ title, meetings, loading }: { title: string; meetings: Meeting[] | undefined; loading: boolean }) {
  return (
    <section className="rounded-card border border-line bg-surface p-4">
      <h3 className="mb-2 text-sm font-semibold text-ink">{title}</h3>
      {loading ? (
        <p className="text-xs text-muted">Loading…</p>
      ) : !meetings || meetings.length === 0 ? (
        <p className="text-xs text-muted">None.</p>
      ) : (
        <ul className="divide-y divide-gray-100">
          {meetings.slice(0, 5).map((m) => (
            <li key={m.id} className="py-2">
              <Link href={`/dashboard/meetings/${m.id}`} className="block hover:underline">
                <p className="truncate text-sm font-medium text-ink">{m.title}</p>
                <p className="text-xs text-muted">
                  {fmtDate(m.start_at, m.timezone)} · {fmtTime(m.start_at, m.timezone)}
                </p>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** Meetings summary for a developer profile. `userId` is the User id, not the employee profile id. */
export function PersonMeetings({ userId }: { userId: number }) {
  const summary = useQuery({
    queryKey: ["meetings", "user-summary", userId],
    queryFn: () => fetchUserMeetingSummary(userId),
    retry: false,
  });
  const upcoming = useQuery({
    queryKey: ["meetings", "person", "upcoming", userId],
    queryFn: () => fetchMeetings({ attendee: userId, scope: "upcoming", ordering: "start_at" }),
    retry: false,
  });
  const past = useQuery({
    queryKey: ["meetings", "person", "past", userId],
    queryFn: () => fetchMeetings({ attendee: userId, scope: "past", ordering: "-start_at" }),
    retry: false,
  });
  const organized = useQuery({
    queryKey: ["meetings", "person", "organized", userId],
    queryFn: () => fetchMeetings({ organizer: userId, ordering: "-start_at" }),
    retry: false,
  });

  if (summary.isError) return null;
  const s = summary.data;
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <Figure label="Upcoming" value={s?.upcoming ?? "…"} />
        <Figure label="Past" value={s?.past ?? "…"} />
        <Figure label="Organized" value={s?.organized ?? "…"} />
        <Figure label="Attended" value={s?.attendance.attended ?? "…"} />
        <Figure label="Absent" value={s?.attendance.absent ?? "…"} />
        <Figure label="Open action items" value={s?.outstanding_action_items ?? "…"} />
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Mini title="Upcoming meetings" meetings={upcoming.data?.results} loading={upcoming.isLoading} />
        <Mini title="Past meetings" meetings={past.data?.results} loading={past.isLoading} />
        <Mini title="Organized" meetings={organized.data?.results} loading={organized.isLoading} />
      </div>
    </div>
  );
}
