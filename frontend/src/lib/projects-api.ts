import { apiClient } from "./api-client";
import { PaginatedResponse, Project, ProjectDetail } from "./types";

export async function fetchProjects(search?: string) {
  const { data } = await apiClient.get<PaginatedResponse<Project>>("/projects/", {
    params: search ? { search } : undefined,
  });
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
  client: number;
  name: string;
  description?: string;
  priority?: string;
  start_date?: string;
  deadline?: string;
}

export async function createProject(payload: CreateProjectPayload) {
  const { data } = await apiClient.post<ProjectDetail>("/projects/", payload);
  return data;
}
