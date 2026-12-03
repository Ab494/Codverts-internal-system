import { apiClient } from "./api-client";
import type { PaginatedResponse } from "./types";

/** The functional pieces shared by every Codverts system. */
export const CORE_MODULES = [
  "User Management",
  "Device Inventory",
  "POS",
  "Commissions and Incentives",
  "Reports",
];

export interface ProjectModule {
  id: number;
  project: number;
  project_name: string;
  name: string;
  description: string;
  status: "planned" | "in_progress" | "live";
  owner: number | null;
  owner_name: string;
}

export interface ModuleInput {
  project: number;
  name: string;
  description?: string;
  status?: ProjectModule["status"];
  owner?: number | null;
}

export interface ProjectDeployment {
  environment?: import("./systems-api").DeploymentEnvironment;
  id: number;
  project: number;
  project_name: string;
  client: number;
  client_name: string;
  status: "active" | "suspended" | "decommissioned";
  environment_url: string;
  host: string;
  started_on: string | null;
  plan: string;
  monthly_price: string | null;
  notes: string;
}

export interface DeploymentInput {
  environment?: import("./systems-api").DeploymentEnvironment;
  project: number;
  client: number;
  status: ProjectDeployment["status"];
  environment_url: string;
  host: string;
  started_on: string | null;
  plan: string;
  monthly_price: string | null;
  notes: string;
}

export async function fetchProjectModules(project: number) {
  const { data } = await apiClient.get<PaginatedResponse<ProjectModule>>("/system-modules/", { params: { project } });
  return data.results;
}

export async function createProjectModule(payload: ModuleInput) {
  const { data } = await apiClient.post<ProjectModule>("/system-modules/", payload);
  return data;
}

export async function updateProjectModule(id: number, payload: Partial<ModuleInput>) {
  const { data } = await apiClient.patch<ProjectModule>(`/system-modules/${id}/`, payload);
  return data;
}

export async function fetchProjectDeployments(project: number) {
  const { data } = await apiClient.get<PaginatedResponse<ProjectDeployment>>("/system-deployments/", {
    params: { project },
  });
  return data.results;
}

export async function createProjectDeployment(payload: DeploymentInput) {
  const { data } = await apiClient.post<ProjectDeployment>("/system-deployments/", payload);
  return data;
}

export async function updateProjectDeployment(id: number, payload: Partial<DeploymentInput>) {
  const { data } = await apiClient.patch<ProjectDeployment>(`/system-deployments/${id}/`, payload);
  return data;
}
