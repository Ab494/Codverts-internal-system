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

let logoutPending = false;

export async function logout() {
  if (logoutPending) return;
  logoutPending = true;

  const access = localStorage.getItem("access_token");
  clearTokens();

  try {
    if (access) {
      await fetch(
        `${process.env.NEXT_PUBLIC_API_BASE_URL}/account-management/password-vault/revoke/`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${access}`,
          },
          cache: "no-store",
          signal: AbortSignal.timeout(3000),
        },
      );
    }
  } catch {
    // Logout must complete even if vault revocation is unavailable.
  } finally {
    clearTokens();
    window.location.replace("/login");
  }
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
