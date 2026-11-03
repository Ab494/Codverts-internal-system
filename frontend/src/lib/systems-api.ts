import { apiClient } from "./api-client";
import { PaginatedResponse, System } from "./types";

export interface SystemPayload {
  name: string;
  kind: System["kind"];
  status: System["status"];
  description: string;
  repository_url: string;
}

export async function fetchSystems(search?: string) {
  const { data } = await apiClient.get<PaginatedResponse<System>>("/systems/", {
    params: search ? { search } : undefined,
  });
  return data;
}

export async function createSystem(payload: SystemPayload) {
  const { data } = await apiClient.post<System>("/systems/", payload);
  return data;
}

export async function updateSystem(id: number, payload: Partial<SystemPayload>) {
  const { data } = await apiClient.patch<System>(`/systems/${id}/`, payload);
  return data;
}
