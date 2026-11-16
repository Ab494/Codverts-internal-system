import { apiClient } from "./api-client";
import type { PaginatedResponse, ProjectAccess, ProjectHandover } from "./types";

export async function fetchHandover(projectId: number) {
  const { data } = await apiClient.get<PaginatedResponse<ProjectHandover>>("/project-handovers/", {
    params: { project: projectId },
  });
  return data.results[0] ?? null;
}

export async function createHandover(projectId: number) {
  const { data } = await apiClient.post<ProjectHandover>("/project-handovers/", { project: projectId });
  return data;
}

export async function updateHandover(id: number, payload: Record<string, unknown>) {
  const { data } = await apiClient.patch<ProjectHandover>(`/project-handovers/${id}/`, payload);
  return data;
}

export async function submitHandover(id: number) {
  const { data } = await apiClient.post<ProjectHandover>(`/project-handovers/${id}/submit/`);
  return data;
}

export async function acceptHandover(id: number) {
  const { data } = await apiClient.post<ProjectHandover>(`/project-handovers/${id}/accept/`, { verified: true });
  return data;
}

export async function returnHandover(id: number, note: string) {
  const { data } = await apiClient.post<ProjectHandover>(`/project-handovers/${id}/return/`, { note });
  return data;
}

export async function fetchAccesses(projectId: number) {
  const { data } = await apiClient.get<PaginatedResponse<ProjectAccess>>("/project-access/", {
    params: { project: projectId },
  });
  return data.results;
}

export async function saveAccess(projectId: number, id: number | null, payload: Record<string, unknown>) {
  if (id) {
    const { data } = await apiClient.patch<ProjectAccess>(`/project-access/${id}/`, payload);
    return data;
  }
  const { data } = await apiClient.post<ProjectAccess>("/project-access/", { ...payload, project: projectId });
  return data;
}

export async function deleteAccess(id: number) {
  await apiClient.delete(`/project-access/${id}/`);
}

export async function revealPassword(id: number) {
  const { data } = await apiClient.post<{ password: string }>(`/project-access/${id}/reveal/`);
  return data;
}

export async function handOverAccesses(projectId: number, ids: number[], to: number | null) {
  const { data } = await apiClient.post<{ handed_over: number }>("/project-access/hand-over/", {
    project: projectId,
    ids,
    to,
  });
  return data;
}
