import { apiClient } from "./api-client";
import type { PaginatedResponse, TeamMember } from "./types";

export interface PeopleProfile extends TeamMember {
  date_ended: string | null;
}

export interface EmploymentHistoryEntry {
  id: number;
  effective_from: string;
  department_name: string;
  position_title: string;
  supervisor_name: string;
  employment_type: string;
  status: string;
  reason: string;
}

export const IDENTIFIER_LABELS = {
  national_id: "National ID",
  kra_pin: "KRA PIN",
  nssf_number: "NSSF number",
  sha_number: "SHA number",
  bank_account_number: "Bank account number",
};

export type Identifier = keyof typeof IDENTIFIER_LABELS;
export type MaskedIdentifiers = Record<Identifier, string>;

const employees = "/people/employees/";

export async function fetchPeople(page: number, search: string, employmentType: string, signal: AbortSignal) {
  const { data } = await apiClient.get<PaginatedResponse<TeamMember>>(employees, {
    params: { page, search: search.trim() || undefined, employment_type: employmentType || undefined },
    signal,
  });
  return data;
}

export async function fetchPeopleProfile(id: string, signal: AbortSignal) {
  const { data } = await apiClient.get<PeopleProfile>(`${employees}${id}/`, { signal });
  return data;
}

export async function fetchEmploymentHistory(id: string, page: number, signal: AbortSignal) {
  const { data } = await apiClient.get<PaginatedResponse<EmploymentHistoryEntry>>(
    `${employees}${id}/employment-history/`, { params: { page }, signal },
  );
  return data;
}

export async function fetchMaskedIdentifiers(id: string, signal: AbortSignal) {
  const { data } = await apiClient.get<MaskedIdentifiers>(`${employees}${id}/private-details/`, { signal });
  return data;
}

export async function revealIdentifier(id: string, field: Identifier, signal: AbortSignal) {
  const { data } = await apiClient.post<{ value: string }>(
    `${employees}${id}/private-details/reveal/`, { field }, { signal },
  );
  return data.value;
}
