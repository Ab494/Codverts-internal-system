import { apiClient } from "./api-client";
import type { PaginatedResponse, ProjectTask, ProjectTaskComment } from "./types";

export interface TaskFilters {
  project?: string;
  assignee?: string;
  mine?: boolean;
  overdue?: boolean;
}

function toParams(f: TaskFilters) {
  const p: Record<string, string> = {};
  if (f.project) p.project = f.project;
  if (f.assignee) p.assignee = f.assignee;
  if (f.mine) p.mine = "true";
  if (f.overdue) p.overdue = "true";
  return p;
}

export async function fetchTasks(filters: TaskFilters = {}) {
  const out: ProjectTask[] = [];
  for (let page = 1; page <= 20; page++) {
    const { data } = await apiClient.get<PaginatedResponse<ProjectTask> | ProjectTask[]>("/tasks/", {
      params: { ...toParams(filters), page },
    });
    if (Array.isArray(data)) return data;
    out.push(...data.results);
    if (!data.next) break;
  }
  return out;
}

export async function fetchTask(id: number) {
  const { data } = await apiClient.get<ProjectTask>(`/tasks/${id}/`);
  return data;
}

export async function fetchTaskMeta() {
  const { data } = await apiClient.get<{ can_create: boolean }>("/tasks/meta/");
  return data;
}

export async function createTask(payload: Record<string, unknown>) {
  const { data } = await apiClient.post<ProjectTask>("/tasks/", payload);
  return data;
}

export async function updateTask(id: number, payload: Record<string, unknown>) {
  const { data } = await apiClient.patch<ProjectTask>(`/tasks/${id}/`, payload);
  return data;
}

export async function deleteTask(id: number) {
  await apiClient.delete(`/tasks/${id}/`);
}

export async function fetchTaskComments(task: number) {
  const { data } = await apiClient.get<PaginatedResponse<ProjectTaskComment> | ProjectTaskComment[]>(
    "/task-comments/",
    { params: { task } },
  );
  return Array.isArray(data) ? data : data.results;
}

export async function addTaskComment(task: number, kind: string, body: string) {
  const { data } = await apiClient.post<ProjectTaskComment>("/task-comments/", { task, kind, body });
  return data;
}

export interface PhaseOption {
  id: number;
  name: string;
  order: number;
  status: string;
}

export async function fetchPhases(project: number) {
  const { data } = await apiClient.get<PaginatedResponse<PhaseOption>>("/phases/", { params: { project } });
  return data.results;
}
