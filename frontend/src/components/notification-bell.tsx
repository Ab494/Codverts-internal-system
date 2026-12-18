"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell } from "lucide-react";

import {
  fetchConnectionNotifications, fetchConnectionUnreadCount, fetchOperatorAccess, operatorAccessKey,
  markAllConnectionNotificationsRead, markConnectionNotificationRead,
} from "@/lib/account-management-api";
import { formatDateTime } from "@/lib/format";
import {
  fetchLeaveNotifications, fetchLeaveUnreadCount, markAllLeaveNotificationsRead, markLeaveNotificationRead,
} from "@/lib/leave-notifications-api";
import {
  fetchNotifications, fetchUnreadCount, markAllNotificationsRead, markNotificationRead,
} from "@/lib/meetings-api";

export function NotificationBell({ accountId, showMeetings }: { accountId: number; showMeetings: boolean }) {
  const router = useRouter();
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const key = ["notifications", accountId];

  const leaveCount = useQuery({
    queryKey: [...key, "leave", "count"],
    queryFn: ({ signal }) => fetchLeaveUnreadCount(signal),
    refetchInterval: 30_000,
  });
  const meetingCount = useQuery({
    queryKey: [...key, "meeting", "count"],
    queryFn: fetchUnreadCount,
    enabled: showMeetings,
    refetchInterval: 30_000,
  });
  const leave = useQuery({
    queryKey: [...key, "leave", "list"],
    queryFn: ({ signal }) => fetchLeaveNotifications(signal),
    enabled: open,
  });
  const meetings = useQuery({
    queryKey: [...key, "meeting", "list"],
    queryFn: fetchNotifications,
    enabled: open && showMeetings,
  });
  const connectionAccess = useQuery({
    queryKey: operatorAccessKey(accountId),
    queryFn: ({ signal }) => fetchOperatorAccess(signal),
  });
  const showConnections = connectionAccess.data?.can_manage_connectors === true;
  const connectionCount = useQuery({
    queryKey: [...key, "connection", "count"],
    queryFn: ({ signal }) => fetchConnectionUnreadCount(signal),
    enabled: showConnections,
    refetchInterval: 30_000,
  });
  const connections = useQuery({
    queryKey: [...key, "connection", "list"],
    queryFn: ({ signal }) => fetchConnectionNotifications(signal),
    enabled: open && showConnections,
  });
  const count = (leaveCount.data ?? 0) + (showMeetings ? meetingCount.data ?? 0 : 0)
    + (showConnections ? connectionCount.data ?? 0 : 0);
  const items = [
    ...(showConnections ? (connections.data ?? []).map((item) => ({
      ...item, source: "connection" as const, label: "Account Management",
      href: item.failed ? "/dashboard/account-management?view=integration&attention=1" : "/dashboard/account-management?view=integration",
    })) : []),
    ...(leave.data ?? []).map((item) => ({ ...item, source: "leave" as const, label: "Leave" })),
    ...(showMeetings ? (meetings.data ?? []).map((item) => ({
      ...item, source: "meeting" as const, label: item.kind_label,
      href: item.meeting ? `/dashboard/meetings/${item.meeting}` : "",
    })) : []),
  ].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
  const loading = leave.isLoading || (showMeetings && meetings.isLoading) || (showConnections && connections.isLoading);
  const failed = leave.isError || (showMeetings && meetings.isError) || (showConnections && connections.isError);

  const refresh = () => client.invalidateQueries({ queryKey: key });
  const read = useMutation({
    mutationFn: async ({ id, source }: { id: number; source: "leave" | "meeting" | "connection" }) => {
      if (source === "leave") await markLeaveNotificationRead(id);
      else if (source === "connection") await markConnectionNotificationRead(id);
      else await markNotificationRead(id);
    },
    onSettled: refresh,
    meta: { silent: true },
  });
  const readAll = useMutation({
    mutationFn: async () => {
      const outcomes = await Promise.allSettled([
        markAllLeaveNotificationsRead(),
        ...(showMeetings ? [markAllNotificationsRead()] : []),
        ...(showConnections ? [markAllConnectionNotificationsRead()] : []),
      ]);
      if (outcomes.some((item) => item.status === "rejected")) throw new Error("Couldn’t mark all notifications as read.");
    },
    onSettled: refresh,
    meta: { silent: true },
  });

  useEffect(() => {
    function onDown(event: MouseEvent) {
      if (ref.current && !ref.current.contains(event.target as Node)) setOpen(false);
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-label={count > 0 ? `Notifications, ${count} unread` : "Notifications"}
        aria-expanded={open}
        className="relative rounded-control p-2 text-white transition-colors hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
      >
        <Bell className="h-5 w-5" aria-hidden="true" />
        {count > 0 && (
          <span className="absolute right-0 top-0 flex h-5 min-w-5 items-center justify-center rounded-full bg-red-600 px-1 text-[0.7rem] leading-none font-semibold text-white">
            {count > 9 ? "9+" : count}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-2 w-80 rounded-card border border-line bg-surface shadow-lg max-sm:fixed max-sm:inset-x-4 max-sm:top-14 max-sm:w-auto">
          <div className="flex items-center justify-between border-b border-line px-3 py-2">
            <span className="text-sm font-semibold text-ink">Notifications</span>
            <button type="button" disabled={count === 0 || readAll.isPending} onClick={() => readAll.mutate()}
              className="text-xs text-brand-700 hover:underline disabled:opacity-40">
              Mark all read
            </button>
          </div>
          <ul className="max-h-96 overflow-y-auto">
            {loading && <li className="p-3 text-xs text-muted">Loading…</li>}
            {failed && <li className="p-3 text-xs text-muted">Some notifications couldn’t be loaded. Try opening the bell again.</li>}
            {readAll.isError && <li role="alert" className="p-3 text-xs text-red-700">{readAll.error.message}</li>}
            {!loading && !failed && items.length === 0 && <li className="p-3 text-xs text-muted">No notifications yet.</li>}
            {items.map((item) => (
              <li key={`${item.source}:${item.id}`}>
                <button
                  type="button"
                  onClick={() => {
                    if (!item.is_read) read.mutate(item);
                    setOpen(false);
                    if (item.href) router.push(item.href);
                  }}
                  className={`block w-full border-b border-gray-100 px-3 py-2 text-left hover:bg-gray-50 ${item.is_read ? "" : "bg-brand-50/60"}`}
                >
                  <p className={`text-sm ${item.is_read ? "text-gray-700" : "font-medium text-ink"}`}>{item.message}</p>
                  <p className="mt-0.5 text-xs text-muted">{item.label} · {formatDateTime(item.created_at)}</p>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
