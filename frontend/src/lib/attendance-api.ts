import { apiClient } from "./api-client";
import type { PaginatedResponse } from "./types";

export interface AttendanceInput {
  employee: number;
  started_at: string;
  ended_at: string;
}

export interface AttendanceEntry extends AttendanceInput {
  id: number;
  employee_name: string;
  employee_code: string;
  duration_seconds: number;
  source_label: string;
}

export interface AttendanceEmployee {
  id: number;
  name: string;
  employee_id: string;
}

const endpoint = "/people/attendance/";

export async function fetchAttendance(page: number, search: string, date: string, signal: AbortSignal) {
  const { data } = await apiClient.get<PaginatedResponse<AttendanceEntry>>(endpoint, {
    params: { page, search: search.trim() || undefined, date: date || undefined }, signal,
  });
  return data;
}

export async function fetchAttendanceEmployees(signal: AbortSignal) {
  const { data } = await apiClient.get<AttendanceEmployee[]>(`${endpoint}employees/`, { signal });
  return data;
}

export async function saveAttendance(id: number | undefined, input: AttendanceInput) {
  if (id === undefined) await apiClient.post(endpoint, input);
  else await apiClient.put(`${endpoint}${id}/`, input);
}
