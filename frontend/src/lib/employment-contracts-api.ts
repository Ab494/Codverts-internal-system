import { apiClient } from "./api-client";
import type { PaginatedResponse } from "./types";

export const CONTRACT_KINDS = {
  permanent: "Permanent",
  fixed_term: "Fixed-term",
  internship: "Internship",
  contractor: "Contractor",
  other: "Other",
};

export type ContractKind = keyof typeof CONTRACT_KINDS;

export interface ContractInput {
  employee: number;
  kind: ContractKind;
  start_date: string;
  end_date: string | null;
  signed_document: number | null;
}

export interface EmploymentContract extends ContractInput {
  id: number;
  employee_name: string;
  employee_code: string;
  kind_label: string;
  status: "scheduled" | "active" | "expired";
  signed_document_title: string;
  signed_document_name: string;
}

const endpoint = "/people/contracts/";

export async function fetchContracts(page: number, search: string, status: string, signal: AbortSignal, employee?: number) {
  const { data } = await apiClient.get<PaginatedResponse<EmploymentContract>>(endpoint, {
    params: { page, employee, search: search.trim() || undefined, status: status || undefined }, signal,
  });
  return data;
}

export async function fetchSignedDocuments(employee: string, signal: AbortSignal) {
  const { data } = await apiClient.get<{ id: number; title: string }[]>(`${endpoint}signed-documents/`, {
    params: { employee }, signal,
  });
  return data;
}

export async function saveContract(id: number | undefined, input: ContractInput) {
  if (id === undefined) await apiClient.post(endpoint, input);
  else await apiClient.put(`${endpoint}${id}/`, input);
}
