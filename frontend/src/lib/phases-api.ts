import { apiClient } from "./api-client";
import type { PaginatedResponse } from "./types";

export interface Phase {
  id: number;
  project: number;
  project_name: string;
  name: string;
  order: number;
  status: "planned" | "in_progress" | "completed";
  start_date: string | null;
  end_date: string | null;
  payment_percent: string | null;
  task_total: number | null;
  task_done: number | null;
}

export interface PhasePayload {
  project: number;
  name: string;
  order: number;
  status: Phase["status"];
  start_date: string | null;
  end_date: string | null;
  payment_percent: string | null;
}

export const DEFAULT_PHASES = [
  "Discovery and requirements",
  "Design",
  "Build",
  "Testing and acceptance",
  "Deployment and go-live",
  "Handover and support",
];

export async function fetchProjectPhases(project: number) {
  const { data } = await apiClient.get<PaginatedResponse<Phase>>("/phases/", { params: { project } });
  return data.results;
}

export async function createPhase(payload: PhasePayload) {
  const { data } = await apiClient.post<Phase>("/phases/", payload);
  return data;
}

export async function updatePhase(id: number, payload: Partial<PhasePayload>) {
  const { data } = await apiClient.patch<Phase>(`/phases/${id}/`, payload);
  return data;
}

export async function deletePhase(id: number) {
  await apiClient.delete(`/phases/${id}/`);
}
