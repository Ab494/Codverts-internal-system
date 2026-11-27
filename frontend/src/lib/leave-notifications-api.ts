import { apiClient } from "./api-client";

interface LeaveNotification {
  id: number;
  message: string;
  href: string;
  created_at: string;
  is_read: boolean;
}

const endpoint = "/me/notifications/";

export async function fetchLeaveNotifications(signal: AbortSignal) {
  const { data } = await apiClient.get<LeaveNotification[]>(endpoint, { signal });
  return data;
}

export async function fetchLeaveUnreadCount(signal: AbortSignal) {
  const { data } = await apiClient.get<{ count: number }>(`${endpoint}unread-count/`, { signal });
  return data.count;
}

export async function markLeaveNotificationRead(id: number) {
  await apiClient.post(`${endpoint}${id}/read/`);
}

export async function markAllLeaveNotificationsRead() {
  await apiClient.post(`${endpoint}read-all/`);
}
