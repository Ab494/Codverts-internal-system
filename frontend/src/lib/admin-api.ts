import { apiClient } from "./api-client";
import { AdminUser, AuditLog, Department, PaginatedResponse, PermissionGroup, Role } from "./types";

export interface UsersQuery {
  search?: string;
  page?: number;
  page_size?: number;
  ordering?: string;
}

export async function fetchUsers(query?: string | UsersQuery) {
  const q: UsersQuery = typeof query === "string" ? { search: query } : (query ?? {});
  const params: Record<string, string | number> = {};
  if (q.search) params.search = q.search;
  if (q.page) params.page = q.page;
  if (q.page_size) params.page_size = q.page_size;
  if (q.ordering) params.ordering = q.ordering;
  const { data } = await apiClient.get<PaginatedResponse<AdminUser>>("/users/", { params });
  return data;
}

export async function setUserActive(id: number, is_active: boolean) {
  const { data } = await apiClient.patch<AdminUser>(`/users/${id}/`, { is_active });
  return data;
}

export async function fetchRoles() {
  const { data } = await apiClient.get<PaginatedResponse<Role>>("/roles/");
  return data;
}

export async function fetchPermissionCatalogue() {
  const { data } = await apiClient.get<PermissionGroup[]>("/roles/catalogue/");
  return data;
}

export interface RolePayload {
  name: string;
  description: string;
  permission_codes: string[];
}

export async function createRole(payload: RolePayload) {
  const { data } = await apiClient.post<Role>("/roles/", payload);
  return data;
}

export async function updateRole(id: number, payload: Partial<RolePayload>) {
  const { data } = await apiClient.patch<Role>(`/roles/${id}/`, payload);
  return data;
}

export interface UserPayload {
  email: string;
  first_name: string;
  last_name: string;
  phone?: string;
  password?: string;
  is_active?: boolean;
  role_ids: number[];
}

export async function createUser(payload: UserPayload) {
  const { data } = await apiClient.post<AdminUser>("/users/", payload);
  return data;
}

export async function updateUser(id: number, payload: Partial<UserPayload>) {
  const { data } = await apiClient.patch<AdminUser>(`/users/${id}/`, payload);
  return data;
}

export interface AuditLogParams {
  page?: number;
  search?: string;
  action?: string;
  model_label?: string;
  actor?: number;
}

export async function fetchAuditLogs(params: AuditLogParams) {
  const clean = Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== undefined && v !== "")
  );
  const { data } = await apiClient.get<PaginatedResponse<AuditLog>>("/audit-logs/", {
    params: clean,
  });
  return data;
}

export async function fetchAuditModelLabels() {
  const { data } = await apiClient.get<string[]>("/audit-logs/model-labels/");
  return data;
}

export async function fetchDepartments(search?: string) {
  const { data } = await apiClient.get<PaginatedResponse<Department>>("/departments/", {
    params: search ? { search } : undefined,
  });
  return data;
}

export interface DepartmentPayload {
  name: string;
  description?: string;
}

export async function createDepartment(payload: DepartmentPayload) {
  const { data } = await apiClient.post<Department>("/departments/", payload);
  return data;
}

export async function updateDepartment(id: number, payload: Partial<DepartmentPayload>) {
  const { data } = await apiClient.patch<Department>(`/departments/${id}/`, payload);
  return data;
}

export async function deleteRole(id: number) {
  await apiClient.delete(`/roles/${id}/`);
}
