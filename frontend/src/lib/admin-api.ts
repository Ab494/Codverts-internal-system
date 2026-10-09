import { apiClient } from "./api-client";
import { AdminUser, PaginatedResponse, Role } from "./types";

export async function fetchUsers(search?: string) {
  const { data } = await apiClient.get<PaginatedResponse<AdminUser>>("/users/", {
    params: search ? { search } : undefined,
  });
  return data;
}

export async function fetchRoles() {
  const { data } = await apiClient.get<PaginatedResponse<Role>>("/roles/");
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