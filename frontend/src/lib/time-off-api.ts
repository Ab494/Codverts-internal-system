import { apiClient } from "./api-client";
import type { PaginatedResponse } from "./types";

export interface TimeOffDates {
  start_date: string;
  end_date: string;
}

export interface TimeOffRequest extends TimeOffDates {
  id: number;
  status: "waiting_for_approval" | "approved" | "rejected";
}

interface ReviewRequest extends TimeOffRequest {
  employee_name: string;
  employee_id: string;
}

export type ReviewScope = "team" | "hr";
export type TimeOffDecision = "approved" | "rejected";

export async function fetchTimeOff(page: number, signal: AbortSignal) {
  const { data } = await apiClient.get<PaginatedResponse<TimeOffRequest>>("/me/time-off/", {
    params: { page }, signal,
  });
  return data;
}

export async function requestTimeOff(dates: TimeOffDates) {
  await apiClient.post("/me/time-off/", dates);
}

export async function fetchTimeOffReviews(scope: ReviewScope, page: number, signal: AbortSignal) {
  const { data } = await apiClient.get<PaginatedResponse<ReviewRequest>>(`/me/time-off/review/${scope}/`, {
    params: { page }, signal,
  });
  return data;
}

export async function decideTimeOff(scope: ReviewScope, id: number, status: TimeOffDecision) {
  await apiClient.post(`/me/time-off/review/${scope}/${id}/`, { status });
}
