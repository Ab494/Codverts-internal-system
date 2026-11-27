import { apiClient } from "./api-client";
import type { PaginatedResponse } from "./types";

export interface TimeOffDates {
  start_date: string;
  end_date: string;
}

export type DayCount = "calendar" | "working";

export interface AvailableLeaveType {
  code: string;
  name: string;
  day_count: DayCount;
}

export interface LeaveRule {
  effective_from: string;
  day_count: DayCount;
  employment_types: string[];
  annual_allowance_days: number | null;
}

export interface LeaveBalance {
  code: string;
  name: string;
  allowance: number | null;
  approved: number;
  pending: number;
  remaining: number | null;
}

export interface MyLeaveBalances {
  year: number;
  balances: LeaveBalance[];
}

export interface LeavePolicyType {
  code: string;
  name: string;
  is_active: boolean;
  rules: LeaveRule[];
}

export interface LeavePolicyInput {
  name: string;
  is_active: boolean;
  rule: LeaveRule;
}

export const DAY_COUNT_LABELS: Record<DayCount, string> = {
  calendar: "Calendar days",
  working: "Working days (Monday to Friday)",
};

export function countLeaveDays(start: string, end: string, method: DayCount) {
  if (!start || !end || end < start) return 0;
  const first = new Date(start);
  const span = (Date.parse(end) - first.getTime()) / 86_400_000 + 1;
  if (method === "calendar") return span;
  const weekday = first.getUTCDay();
  const extra = Array.from({ length: span % 7 }, (_, offset) => (weekday + offset) % 7)
    .filter((day) => day > 0 && day < 6).length;
  return Math.floor(span / 7) * 5 + extra;
}

export function dayCountSteps(method: DayCount) {
  return [
    "Count from the start date through the end date, including both dates.",
    method === "working" ? "Count Monday to Friday only." : "Weekends are included.",
  ];
}

export interface TimeOffApplication extends TimeOffDates {
  leave_type: string;
  reason: string;
}

export interface TimeOffRequest extends TimeOffDates {
  id: number;
  days: number;
  leave_type: string;
  leave_type_name: string;
  day_count: DayCount;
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

export async function fetchAvailableLeaveTypes(startDate: string, signal: AbortSignal) {
  const { data } = await apiClient.get<AvailableLeaveType[]>("/me/time-off/types/", {
    params: { start_date: startDate || undefined }, signal,
  });
  return data;
}

export async function fetchLeavePolicies(signal: AbortSignal) {
  const { data } = await apiClient.get<LeavePolicyType[]>("/people/leave-types/", { signal });
  return data;
}

export async function fetchMyLeaveBalances(signal: AbortSignal) {
  const { data } = await apiClient.get<MyLeaveBalances>("/me/time-off/balances/", { signal });
  return data;
}

export async function saveLeavePolicy(code: string | undefined, input: LeavePolicyInput) {
  const url = "/people/leave-types/";
  if (code) await apiClient.put(`${url}${code}/`, input);
  else await apiClient.post(url, input);
}
