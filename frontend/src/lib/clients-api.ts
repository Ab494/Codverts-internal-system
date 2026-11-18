import { apiClient } from "./api-client";
import { Client, ClientDetail, PaginatedResponse } from "./types";

export interface ClientListParams {
  search?: string;
  status?: string;
  page?: number;
  page_size?: number;
  ordering?: string;
}

/** Accepts a plain search string (old call style) or a params object. */
export async function fetchClients(arg?: string | ClientListParams) {
  const params: ClientListParams = typeof arg === "string" ? (arg ? { search: arg } : {}) : (arg ?? {});
  const { data } = await apiClient.get<PaginatedResponse<Client>>("/clients/", { params });
  return data;
}

export async function fetchClient(id: number) {
  const { data } = await apiClient.get<ClientDetail>(`/clients/${id}/`);
  return data;
}

export interface PrimaryContactPayload {
  first_name: string;
  last_name?: string;
  job_title?: string;
  email?: string;
  phone?: string;
}

export interface CreateClientPayload {
  name: string;
  industry?: string;
  email?: string;
  phone?: string;
  website?: string;
  address?: string;
  notes?: string;
  primary_contact?: PrimaryContactPayload;
}

export type ClientPayload = CreateClientPayload;

export async function createClient(payload: CreateClientPayload) {
  const { data } = await apiClient.post<ClientDetail>("/clients/", payload);
  return data;
}

export async function updateClient(id: number, payload: Partial<ClientPayload>) {
  const { data } = await apiClient.patch<ClientDetail>(`/clients/${id}/`, payload);
  return data;
}
