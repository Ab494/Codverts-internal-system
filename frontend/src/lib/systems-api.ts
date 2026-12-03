import { apiClient } from "./api-client";
import { Deployment, SystemModule } from "./types";

export interface ModulePayload {
  system: number;
  name: string;
  description: string;
  status: SystemModule["status"];
  owner: number | null;
}

export async function createModule(payload: ModulePayload) {
  const { data } = await apiClient.post<SystemModule>("/system-modules/", payload);
  return data;
}

export async function updateModule(id: number, payload: Partial<ModulePayload>) {
  const { data } = await apiClient.patch<SystemModule>(`/system-modules/${id}/`, payload);
  return data;
}

export const deploymentEnvironments = {
  "": "Unspecified",
  production: "Production",
  staging: "Staging",
  demo: "Demo",
} as const;

export type DeploymentEnvironment = keyof typeof deploymentEnvironments;

export interface DeploymentPayload {
  environment?: DeploymentEnvironment;
  system: number;
  client: number;
  status: Deployment["status"];
  environment_url: string;
  host: string;
  started_on: string | null;
  plan: string;
  monthly_price: string | null;
  notes: string;
}

export async function createDeployment(payload: DeploymentPayload) {
  const { data } = await apiClient.post<Deployment>("/system-deployments/", payload);
  return data;
}

export async function updateDeployment(id: number, payload: Partial<DeploymentPayload>) {
  const { data } = await apiClient.patch<Deployment>(`/system-deployments/${id}/`, payload);
  return data;
}
