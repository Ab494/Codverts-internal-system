"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell } from "lucide-react";
import {
  fetchNotifications, fetchUnreadCount, markAllNotificationsRead, markNotificationRead,
  type MeetingNotification,
} from "@/lib/meetings-api";
import { fmtStamp } from "@/lib/meeting-ui";

export function NotificationBell() {
  const router = useRouter();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  const { data: count = 0 } = useQuery({
    queryKey: ["meeting-notifications", "count"],
    queryFn: fetchUnreadCount,
    refetchInterval: 30_000,
  });
  const { data: items, isLoading } = useQuery({
    queryKey: ["meeting-notifications", "list"],
    queryFn: fetchNotifications,
    enabled: open,
  });

  const refresh = () => qc.invalidateQueries({ queryKey: ["meeting-notifications"] });
  const read = useMutation({ mutationFn: markNotificationRead, onSuccess: refresh, meta: { silent: true } });
  const readAll = useMutation({ mutationFn: markAllNotificationsRead, onSuccess: refresh, meta: { silent: true } });

  useEffect(() => {
    function onDown(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, []);

  function openItem(n: MeetingNotification) {
    if (!n.is_read) read.mutate(n.id);
    setOpen(false);
    if (n.meeting) router.push(`/dashboard/meetings/${n.meeting}`);
  }

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label={count > 0 ? `Notifications, ${count} unread` : "Notifications"}
        aria-expanded={open}
        className="relative rounded-control p-2 text-white transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
      >
        <Bell className="h-5 w-5" aria-hidden="true" />
        {count > 0 && (
          <span className="absolute right-0.5 top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-semibold text-white">
            {count > 9 ? "9+" : count}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-2 w-80 rounded-card border border-line bg-surface shadow-lg">
          <div className="flex items-center justify-between border-b border-line px-3 py-2">
            <span className="text-sm font-semibold text-ink">Notifications</span>
            <button
              type="button"
              disabled={count === 0 || readAll.isPending}
              onClick={() => readAll.mutate()}
              className="text-xs text-brand-700 hover:underline disabled:opacity-40"
            >
              Mark all read
            </button>
          </div>
          <ul className="max-h-96 overflow-y-auto">
            {isLoading && <li className="p-3 text-xs text-muted">Loading…</li>}
            {items && items.length === 0 && <li className="p-3 text-xs text-muted">No notifications yet.</li>}
            {items?.map((n) => (
              <li key={n.id}>
                <button
                  type="button"
                  onClick={() => openItem(n)}
                  className={`block w-full border-b border-gray-100 px-3 py-2 text-left hover:bg-gray-50 ${n.is_read ? "" : "bg-brand-50/60"}`}
                >
                  <p className={`text-sm ${n.is_read ? "text-gray-700" : "font-medium text-ink"}`}>{n.message}</p>
                  <p className="mt-0.5 text-xs text-muted">
                    {n.kind_label} · {fmtStamp(n.created_at)}
                  </p>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
