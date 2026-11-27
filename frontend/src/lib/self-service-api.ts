import { apiClient } from "./api-client";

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

export async function fetchMyContext(signal: AbortSignal) {
  const { data } = await apiClient.get<MyContext>("/me/context/", { signal });
  return data;
}

export async function fetchMyProfile(signal: AbortSignal) {
  const { data } = await apiClient.get<MyProfile>("/me/profile/", { signal });
  return data;
}
