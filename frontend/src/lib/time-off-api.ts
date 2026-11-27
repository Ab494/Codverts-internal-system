import { apiClient } from "./api-client";
import type { PaginatedResponse } from "./types";

export interface TimeOffDates {
  start_date: string;
  end_date: string;
}

export const LEAVE_TYPES = {
  annual: "Annual leave",
  sick: "Sick leave",
  compassionate: "Compassionate leave",
  unpaid: "Unpaid leave",
  other: "Other leave",
};

export type LeaveType = keyof typeof LEAVE_TYPES;

export interface TimeOffApplication extends TimeOffDates {
  leave_type: LeaveType;
  reason: string;
}

export interface TimeOffRequest extends TimeOffDates {
  id: number;
  days: number;
  leave_type: LeaveType | "";
  reason: string;
  status: "waiting_for_approval" | "approved" | "rejected";
}

export interface ReviewRequest extends TimeOffRequest {
  employee_name: string;
  employee_id: string;
  reviewed_by: string;
  decided_at: string | null;
}

export type ReviewScope = "team" | "hr";
export type ReviewView = "pending" | "reviewed";
export type TimeOffDecision = "approved" | "rejected";

export async function fetchTimeOff(page: number, pageSize: number, search: string, signal: AbortSignal) {
  const { data } = await apiClient.get<PaginatedResponse<TimeOffRequest>>("/me/time-off/", {
    params: { page, page_size: pageSize, search: search.trim() || undefined }, signal,
  });
  return data;
}

export async function requestTimeOff(application: TimeOffApplication) {
  await apiClient.post("/me/time-off/", application);
}

export async function fetchTimeOffReviews(
  scope: ReviewScope, page: number, view: ReviewView, signal: AbortSignal, filters?: { pageSize: number; search: string },
) {
  const { data } = await apiClient.get<PaginatedResponse<ReviewRequest>>(`/me/time-off/review/${scope}/`, {
    params: { page, view: view === "reviewed" ? view : undefined, page_size: filters?.pageSize,
      search: filters?.search.trim() || undefined }, signal,
  });
  return data;
}

export async function decideTimeOff(scope: ReviewScope, id: number, status: TimeOffDecision) {
  await apiClient.post(`/me/time-off/review/${scope}/${id}/`, { status });
}
