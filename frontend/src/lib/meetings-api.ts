import { apiClient } from "./api-client";
import type { PaginatedResponse } from "./types";

export type MeetingStatus = "scheduled" | "completed" | "cancelled";

export interface MeetingAttendee {
  id: number;
  user: number;
  user_name: string;
  job_title: string;
  department: string;
  attendance_type: "required" | "optional";
  invitation_status: "pending" | "accepted" | "declined";
  attendance_status: "not_recorded" | "attended" | "absent" | "excused";
  responded_at: string | null;
}

export interface AgendaItem {
  id: number;
  meeting: number;
  title: string;
  description: string;
  presenter: number | null;
  presenter_name: string;
  duration_minutes: number | null;
  order: number;
  is_completed: boolean;
}

export interface Meeting {
  id: number;
  title: string;
  description: string;
  meeting_type: string;
  status: MeetingStatus;
  priority: string;
  start_at: string;
  end_at: string;
  timezone: string;
  location: string;
  online_url: string;
  organizer: number;
  organizer_name: string;
  department: number | null;
  department_name: string;
  projects: number[];
  project_list: { id: number; name: string }[];
  attendees: MeetingAttendee[];
  agenda_items: AgendaItem[];
  action_item_count: number;
  reschedule_count: number;
  cancelled_reason: string;
  cancelled_at: string | null;
  completed_at: string | null;
  my_invitation_status: string;
  my_role: "" | "organizer" | "required" | "optional";
  can_edit: boolean;
  can_cancel: boolean;
  can_delete: boolean;
  created_at: string;
  updated_at: string;
}

export interface MeetingMinutes {
  summary: string;
  topics_discussed: string;
  decisions: string;
  challenges: string;
  recommendations: string;
  next_steps: string;
  updated_by_name: string;
  updated_at: string | null;
}

export interface MeetingActivity {
  id: number;
  action: string;
  action_label: string;
  summary: string;
  actor_name: string;
  created_at: string;
}

export interface MeetingAttachment {
  id: number;
  meeting: number;
  title: string;
  kind: string;
  original_name: string;
  size: number;
  uploaded_by_name: string;
  uploaded_at: string;
}

export interface MeetingStats {
  total: number;
  upcoming: number;
  today: number;
  completed: number;
  cancelled: number;
  missing_minutes: number;
  pending_action_items: number;
  my_pending_invitations: number;
  permissions: { can_create: boolean; can_view_reports: boolean; can_view_all: boolean };
}

export interface ActionItem {
  id: number;
  title: string;
  description: string;
  project: number | null;
  project_name: string;
  assignee: number | null;
  assignee_name: string;
  status: string;
  priority: string;
  due_date: string | null;
  is_overdue: boolean;
  source_meeting: number | null;
  source_meeting_title: string;
}

export interface Lookups {
  users: { id: number; name: string; job_title: string; department: string }[];
  departments: { id: number; name: string }[];
  projects: { id: number; name: string }[];
}

export type MeetingQuery = Record<string, string | number | undefined>;

function clean(q: MeetingQuery) {
  return Object.fromEntries(Object.entries(q).filter(([, v]) => v !== undefined && v !== ""));
}

export async function fetchMeetings(q: MeetingQuery = {}) {
  const { data } = await apiClient.get<PaginatedResponse<Meeting>>("/meetings/", { params: clean(q) });
  return data;
}
export async function fetchMeeting(id: number) {
  const { data } = await apiClient.get<Meeting>(`/meetings/${id}/`);
  return data;
}
export async function fetchMeetingStats() {
  const { data } = await apiClient.get<MeetingStats>("/meetings/stats/");
  return data;
}
export async function fetchLookups() {
  const { data } = await apiClient.get<Lookups>("/meetings/lookups/");
  return data;
}
export async function createMeeting(payload: Record<string, unknown>) {
  const { data } = await apiClient.post<Meeting>("/meetings/", payload);
  return data;
}
export async function updateMeeting(id: number, payload: Record<string, unknown>) {
  const { data } = await apiClient.patch<Meeting>(`/meetings/${id}/`, payload);
  return data;
}
export async function deleteMeeting(id: number) {
  await apiClient.delete(`/meetings/${id}/`);
}
export async function cancelMeeting(id: number, reason: string) {
  const { data } = await apiClient.post<Meeting>(`/meetings/${id}/cancel/`, { reason });
  return data;
}
export async function completeMeeting(id: number) {
  const { data } = await apiClient.post<Meeting>(`/meetings/${id}/complete/`, {});
  return data;
}
export async function respondToMeeting(id: number, response: "accepted" | "declined") {
  const { data } = await apiClient.post<Meeting>(`/meetings/${id}/respond/`, { response });
  return data;
}

export async function addAttendee(id: number, user: number, attendance_type: string) {
  const { data } = await apiClient.post<MeetingAttendee>(`/meetings/${id}/attendees/`, { user, attendance_type });
  return data;
}
export async function updateAttendee(id: number, user: number, payload: Record<string, unknown>) {
  const { data } = await apiClient.patch<MeetingAttendee>(`/meetings/${id}/attendees/${user}/`, payload);
  return data;
}
export async function removeAttendee(id: number, user: number) {
  await apiClient.delete(`/meetings/${id}/attendees/${user}/`);
}

export async function fetchMinutes(id: number) {
  const { data } = await apiClient.get<MeetingMinutes>(`/meetings/${id}/minutes/`);
  return data;
}
export async function saveMinutes(id: number, payload: Partial<MeetingMinutes>) {
  const { data } = await apiClient.put<MeetingMinutes>(`/meetings/${id}/minutes/`, payload);
  return data;
}
export async function fetchActivity(id: number) {
  const { data } = await apiClient.get<MeetingActivity[]>(`/meetings/${id}/activity/`);
  return data;
}

export async function fetchMeetingActionItems(id: number) {
  const { data } = await apiClient.get<ActionItem[]>(`/meetings/${id}/action-items/`);
  return data;
}
export async function createActionItem(id: number, payload: Record<string, unknown>) {
  const { data } = await apiClient.post<ActionItem>(`/meetings/${id}/action-items/`, payload);
  return data;
}
export async function fetchAllActionItems(q: MeetingQuery = {}) {
  const { data } = await apiClient.get<PaginatedResponse<ActionItem>>("/meetings/action-items/", {
    params: clean(q),
  });
  return data;
}

export async function createAgendaItem(payload: Record<string, unknown>) {
  const { data } = await apiClient.post<AgendaItem>("/meeting-agenda/", payload);
  return data;
}
export async function updateAgendaItem(id: number, payload: Record<string, unknown>) {
  const { data } = await apiClient.patch<AgendaItem>(`/meeting-agenda/${id}/`, payload);
  return data;
}
export async function deleteAgendaItem(id: number) {
  await apiClient.delete(`/meeting-agenda/${id}/`);
}
export async function reorderAgenda(meeting: number, order: number[]) {
  const { data } = await apiClient.post<AgendaItem[]>("/meeting-agenda/reorder/", { meeting, order });
  return data;
}

export async function fetchAttachments(meeting: number) {
  const { data } = await apiClient.get<PaginatedResponse<MeetingAttachment>>("/meeting-attachments/", {
    params: { meeting },
  });
  return data.results;
}
export async function uploadAttachment(form: FormData) {
  const { data } = await apiClient.post<MeetingAttachment>("/meeting-attachments/", form);
  return data;
}
export async function deleteAttachment(id: number) {
  await apiClient.delete(`/meeting-attachments/${id}/`);
}
export async function downloadAttachment(a: MeetingAttachment) {
  const res = await apiClient.get(`/meeting-attachments/${a.id}/download/`, { responseType: "blob" });
  const url = URL.createObjectURL(res.data as Blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = a.original_name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
