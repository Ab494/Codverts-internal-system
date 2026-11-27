import { apiClient } from "./api-client";
import type { PaginatedResponse } from "./types";

export const DOCUMENT_CATEGORIES = {
  contract: "Contract",
  letter: "Letter",
  certificate: "Certificate",
  other: "Other document",
};

export type DocumentCategory = keyof typeof DOCUMENT_CATEGORIES;
export type DocumentScope = "hr" | "mine";

export interface EmployeeDocument {
  id: number;
  employee: number;
  employee_name: string;
  employee_code: string;
  title: string;
  category: DocumentCategory;
  category_label: string;
  original_name: string;
  expires_on: string | null;
  visible_to_employee: boolean;
}

export interface DocumentEmployeeOption {
  id: number;
  name: string;
  employee_id: string;
}

const hrEndpoint = "/people/documents/";

function endpoint(scope: DocumentScope) {
  return scope === "hr" ? hrEndpoint : "/me/documents/";
}

export async function fetchEmployeeDocuments(scope: DocumentScope, page: number, search: string, signal: AbortSignal) {
  const { data } = await apiClient.get<PaginatedResponse<EmployeeDocument>>(endpoint(scope), {
    params: { page, search: search.trim() || undefined }, signal,
  });
  return data;
}

export async function fetchDocumentEmployees(signal: AbortSignal) {
  const { data } = await apiClient.get<DocumentEmployeeOption[]>(`${hrEndpoint}employees/`, { signal });
  return data;
}

export async function uploadEmployeeDocument(file: FormData) {
  await apiClient.post(hrEndpoint, file);
}

export async function updateEmployeeDocument(id: number, values: {
  title: string; expires_on: string | null; visible_to_employee: boolean;
}) {
  await apiClient.patch(`${hrEndpoint}${id}/`, values);
}

export async function downloadEmployeeDocument(scope: DocumentScope, item: Pick<EmployeeDocument, "id" | "original_name">) {
  const { data } = await apiClient.get<Blob>(`${endpoint(scope)}${item.id}/download/`, { responseType: "blob" });
  const url = URL.createObjectURL(data);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = item.original_name;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
