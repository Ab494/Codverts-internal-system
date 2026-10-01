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

export interface CreateClientPayload {
  name: string;
  industry?: string;
  email?: string;
  phone?: string;
  website?: string;
  address?: string;
  notes?: string;
}

export async function createClient(payload: CreateClientPayload) {
  const { data } = await apiClient.post<ClientDetail>("/clients/", payload);
  return data;
}