import { apiClient } from "./api-client";
import { Client, ClientDetail, PaginatedResponse } from "./types";

export async function fetchClients(search?: string) {
  const { data } = await apiClient.get<PaginatedResponse<Client>>("/clients/", {
    params: search ? { search } : undefined,
  });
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
