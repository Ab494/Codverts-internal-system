import { apiClient } from "./api-client";
import { PaginatedResponse, Project, ProjectDetail, ProjectTechnicalRecord } from "./types";

export async function fetchProjects(search?: string, extra?: { kind?: string }) {
  const params: Record<string, string> = {};
  if (search) params.search = search;
  if (extra?.kind) params.kind = extra.kind;
  const { data } = await apiClient.get<PaginatedResponse<Project>>("/projects/", { params });
  return data;
}

export interface ProjectsSummary {
  total: number;
  planning: number;
  active: number;
  on_hold: number;
  completed: number;
  cancelled: number;
  custom: number;
  saas: number;
  overdue: number;
}

export async function fetchProjectsSummary() {
  const { data } = await apiClient.get<ProjectsSummary>("/projects/summary/");
  return data;
}

export async function fetchProject(id: number) {
  const { data } = await apiClient.get<ProjectDetail>(`/projects/${id}/`);
  return data;
}

export interface CreateProjectFromSalesOrderPayload {
  sales_order: number;
  name: string;
  start_date?: string;
  deadline?: string;
}

export async function createProjectFromSalesOrder(
  payload: CreateProjectFromSalesOrderPayload
) {
  const { data } = await apiClient.post<ProjectDetail>(
    "/projects/from-sales-order/",
    payload
  );
  return data;
}

export interface CreateProjectPayload {
  client?: number;
  kind?: string;
  based_on?: number;
  name: string;
  description?: string;
  priority?: string;
  start_date?: string;
  deadline?: string;
  status?: string;
  project_manager?: number;
  repository_url?: string;
  requirements?: string;
  technologies?: number[];
  system?: number;
  new_system_name?: string;
  new_system_kind?: string;
  invoice?: number;
}

export async function createProject(payload: CreateProjectPayload) {
  const { data } = await apiClient.post<ProjectDetail>("/projects/", payload);
  return data;
}

export type TechnicalRecordInput = Record<string, string | null>;

export async function fetchTechnicalRecord(projectId: number) {
  const { data } = await apiClient.get<PaginatedResponse<ProjectTechnicalRecord>>(
    "/project-technical/",
    { params: { project: projectId } }
  );
  return data.results[0] ?? null;
}

export async function saveTechnicalRecord(
  projectId: number,
  existingId: number | null,
  payload: TechnicalRecordInput
) {
  if (existingId) {
    const { data } = await apiClient.patch<ProjectTechnicalRecord>(
      `/project-technical/${existingId}/`,
      payload
    );
    return data;
  }
  const { data } = await apiClient.post<ProjectTechnicalRecord>("/project-technical/", {
    ...payload,
    project: projectId,
  });
  return data;
}

export async function updateProjectRequirements(id: number, requirements: string) {
  const { data } = await apiClient.patch<ProjectDetail>(`/projects/${id}/`, { requirements });
  return data;
}

export function apiErrorText(e: unknown) {
  const data = (e as { response?: { data?: unknown } })?.response?.data;
  if (data && typeof data === "object") {
    return Object.entries(data as Record<string, unknown>)
      .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(" ") : String(v)}`)
      .join(" · ");
  }
  return "Could not save. Try again.";
}

export async function updateProject(id: number, payload: Record<string, unknown>) {
  const { data } = await apiClient.patch<ProjectDetail>(`/projects/${id}/`, payload);
  return data;
}

export async function addProjectMember(project: number, user: number, role: string) {
  const { data } = await apiClient.post("/project-members/", { project, user, role });
  return data;
}

export async function removeProjectMember(id: number) {
  await apiClient.delete(`/project-members/${id}/`);
}
