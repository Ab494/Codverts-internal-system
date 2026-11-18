import { apiClient, clearTokens, setTokens } from "./api-client";

export interface LoginCredentials {
  email: string;
  password: string;
}

export async function login(credentials: LoginCredentials) {
  const { data } = await apiClient.post("/auth/token/", credentials);
  setTokens(data.access, data.refresh);
  return data;
}

export function logout() {
  clearTokens();
  window.location.href = "/login";
}

export function isAuthenticated() {
  if (typeof window === "undefined") return false;
  return !!localStorage.getItem("access_token");
}
export interface Me {
  id: number;
  email: string;
  full_name: string;
  is_superuser: boolean;
  roles: string[];
  modules: string[];
  permissions: string[];
}

export async function fetchMe() {
  const { data } = await apiClient.get<Me>("/auth/me/");
  return data;
}
