import { apiClient } from "./api-client";
import type { PaginatedResponse } from "./types";

export interface MyContext {
  has_profile: boolean;
  is_manager: boolean;
  can_hr: boolean;
  can_payroll: boolean;
}

export interface MyProfile {
  full_name: string;
  email: string;
  employee_id: string;
  job_title: string;
  department_name: string;
  supervisor_name: string;
  employment_type: string;
  employment_status: string;
  date_hired: string | null;
  date_ended: string | null;
}

export interface DirectReport {
  id: number;
  full_name: string;
  job_title: string;
  department_name: string;
  employment_status: string;
}

export async function fetchMyContext(signal: AbortSignal) {
  const { data } = await apiClient.get<MyContext>("/me/context/", { signal });
  return data;
}

export async function fetchMyProfile(signal: AbortSignal) {
  const { data } = await apiClient.get<MyProfile>("/me/profile/", { signal });
  return data;
}

export async function fetchMyTeam(page: number, search: string, signal: AbortSignal) {
  const { data } = await apiClient.get<PaginatedResponse<DirectReport>>("/me/team/", {
    params: { page, search: search.trim() || undefined },
    signal,
  });
  return data;
}
