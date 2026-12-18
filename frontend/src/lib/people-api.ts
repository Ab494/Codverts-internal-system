import { apiClient } from "./api-client";
import type { PaginatedResponse, TeamMember } from "./types";

export interface PeopleProfile extends TeamMember {
  date_ended: string | null;
}

export interface EmploymentHistoryEntry {
  id: number;
  effective_from: string;
  department: number | null;
  position: number | null;
  supervisor: number | null;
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

interface DirectoryOptions {
  departments: { id: number; name: string }[];
  statuses: Record<string, string>;
}

export async function fetchDirectoryOptions(signal: AbortSignal) {
  const { data } = await apiClient.get<DirectoryOptions>(`${employees}directory-options/`, { signal });
  return data;
}

interface DirectoryFilters {
  search: string;
  department: string;
  employmentType: string;
  status: string;
}

export async function fetchPeople(page: number, filters: DirectoryFilters, signal: AbortSignal) {
  const { data } = await apiClient.get<PaginatedResponse<TeamMember>>(employees, {
    params: {
      page,
      search: filters.search.trim() || undefined,
      department: filters.department || undefined,
      employment_type: filters.employmentType || undefined,
      employment_status: filters.status || undefined,
    },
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

export interface HireAccountOption {
  id: number;
  full_name: string;
  email: string;
}

export interface HireOptions {
  accounts: HireAccountOption[];
  supervisors: HireAccountOption[];
  departments: { id: number; name: string }[];
  positions: { id: number; title: string; department: number | null }[];
}

export type HirePrivateDetails = Partial<Record<Identifier | "bank_name" | "bank_branch" | "bank_account_name", string>>;

export type HireInput = {
  employee_id: string;
  date_hired: string;
  employment_type: string;
  department: number | null;
  supervisor: number | null;
  private_details: HirePrivateDetails;
} & (
  | { existing_user: number }
  | { new_account: { first_name: string; last_name: string; email: string; password: string } }
) & (
  | { position: number }
  | { position_title: string }
);

export async function fetchHireOptions(signal: AbortSignal) {
  const { data } = await apiClient.get<HireOptions>(`${employees}hire/`, { signal });
  return data;
}

export async function hireEmployee(input: HireInput, signal: AbortSignal) {
  const { data } = await apiClient.post<PeopleProfile>(`${employees}hire/`, input, { signal });
  return data;
}

export interface PersonalDetails {
  date_of_birth: string | null;
  emergency_contact_name: string;
  emergency_contact_phone: string;
}

export async function fetchPersonalDetails(id: string, signal: AbortSignal) {
  const { data } = await apiClient.get<PersonalDetails>(`${employees}${id}/personal-details/`, { signal });
  return data;
}

export async function updatePersonalDetails(id: string, changes: Partial<PersonalDetails>, signal: AbortSignal) {
  await apiClient.patch(`${employees}${id}/personal-details/`, changes, { signal });
}
