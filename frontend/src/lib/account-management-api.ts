import axios from "axios";
import { apiClient } from "./api-client";

const sensitiveClient = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_BASE_URL,
});

sensitiveClient.interceptors.request.use((config) => {
  const access = typeof window !== "undefined"
    ? localStorage.getItem("access_token")
    : null;

  if (!access) {
    throw new Error("Your session is unavailable. Sign in again.");
  }

  config.headers.Authorization = `Bearer ${access}`;
  return config;
});
import type { PaginatedResponse } from "./types";

export type DeploymentAccess = {
  id: number;
  name: string;
  client: string;
  environment: import("./systems-api").DeploymentEnvironment;
  environment_url: string;
  verification: "verified" | "stale" | "unverified" | "unavailable";
  last_verified_at: string | null;
  can_request: boolean;
  can_approve: boolean;
  can_enroll: boolean;
  can_check_connection: boolean;
  installation_id: string | null;
  has_saved_connector: boolean;
  last_connection_check: string | null;
  connection_check_failed: boolean;
  connection_revoked: boolean;
  shared_admin: {
    account: ManagedAccount | null;
    status: ManagedAccount["readiness"] | "unverified" | "permission_required";
    last_password_change: string | null;
  } | null;
};
export type EnrollmentResult = { verified_accounts: number; reset_verified: boolean; enrolled: boolean; shared_admin_found?: boolean };
export type ManagedAccount = {
  id: number;
  display_name: string;
  remote_id: string;
  verified_at: string;
  readiness: "ready" | "protected" | "unavailable" | "not_eligible" | "stale" | "not_configured";
  enabled: boolean;
  can_manage_access: boolean;
  pending_access_enabled: boolean | null;
};
export type RequestStatus = "authorized" | "awaiting_approval" | "approved" | "rejected";
export type ResetRequest = {
  id: string;
  deployment: number;
  deployment_name: string;
  environment_url: string;
  account_name: string;
  requester: number;
  requester_name: string;
  status: RequestStatus;
  reason: string;
  created_at: string;
  decided_at: string | null;
  remote_status: string;
  events: { id: number; actor: number | null; actor_name: string; action: string; created_at: string }[];
};
export type StaffAccessHistoryEntry = {
  id: string;
  deployment_name: string;
  environment_url: string;
  account_name: string;
  requester_name: string;
  requester: number;
  enabled: boolean;
  outcome: string;
  reason: string;
  created_at: string;
  completed_at: string | null;
};

export const operatorAccessKey = (userId: number | undefined) => ["account-management", "access", userId];

export async function fetchOperatorAccess(signal?: AbortSignal) {
  return (await apiClient.get<{ has_access: boolean; can_manage_connectors: boolean; can_view_password_vault: boolean }>(
    "/account-management/context/", { signal },
  )).data;
}

export async function fetchVerificationOverview(signal?: AbortSignal) {
  return (await apiClient.get<{ total: number; verified: number; needs_verification: number }>(
    "/account-management/overview/", { signal },
  )).data;
}

export async function fetchManagedDeployments(page: number, search: string, signal?: AbortSignal, sharedAdmin = false, needsAttention = false) {
  return (await apiClient.get<PaginatedResponse<DeploymentAccess>>("/account-management/", {
    signal, params: { page, search: search || undefined, shared_admin: sharedAdmin || undefined, needs_attention: needsAttention || undefined },
  })).data;
}

export async function fetchManagedAccounts(deployment: number, page: number, search: string, signal?: AbortSignal) {
  return (await apiClient.get<PaginatedResponse<ManagedAccount>>(`/account-management/${deployment}/accounts/`, {
    signal, params: { page, search: search || undefined },
  })).data;
}

export async function enrollManagedDeployment(deployment: number, fields: FormData, checkOnly: boolean) {
  return (await apiClient.post<EnrollmentResult>(`/account-management/${deployment}/enroll/`, {
    ...Object.fromEntries(fields),
    check_only: checkOnly,
  })).data;
}

export async function fetchConnectionSummary(deployment: number, signal?: AbortSignal) {
  return (await apiClient.get<{
    status: "disconnected" | "needs_attention" | "stale" | "verified";
    reset_enabled: boolean | null;
    last_verified_at: string | null;
  }>(`/account-management/${deployment}/connection-summary/`, { signal })).data;
}

export async function issueConnectorInstallerToken(deployment: number, currentPassword: string, allowPasswordChanges: boolean) {
  return (await apiClient.post<{ token: string; expires_at: string }>(`/account-management/${deployment}/issue-installer-token/`, {
    current_password: currentPassword, allow_password_changes: allowPasswordChanges,
  })).data;
}

export async function issueManagedConnectionCode(deployment: number, fields: FormData) {
  return (await apiClient.post<{ code: string; expires_at: string }>(`/account-management/${deployment}/issue-connection-code/`, {
    ...Object.fromEntries(fields), check_only: false,
  })).data;
}

export async function connectManagedDeployment(deployment: number, code: string, currentPassword: string) {
  return (await apiClient.post<EnrollmentResult>(`/account-management/${deployment}/connect-with-code/`, {
    code, current_password: currentPassword,
  })).data;
}

export async function refreshManagedDeployment(deployment: number, currentPassword: string) {
  return (await apiClient.post<EnrollmentResult>(`/account-management/${deployment}/refresh-connection/`, {
    current_password: currentPassword,
  })).data;
}

export async function revokeManagedDeployment(deployment: number, currentPassword: string) {
  await apiClient.post(`/account-management/${deployment}/revoke-connection/`, {
    current_password: currentPassword,
  });
}

export async function fetchResetRequests(deployment: number, page: number, status: RequestStatus | "", signal?: AbortSignal) {
  return (await apiClient.get<PaginatedResponse<ResetRequest>>("/admin-reset-requests/", {
    signal, params: { deployment, page, status: status || undefined },
  })).data;
}

export async function fetchResetHistory(page: number, search: string, outcome: string, signal?: AbortSignal) {
  return (await apiClient.get<PaginatedResponse<ResetRequest>>("/admin-reset-requests/", {
    signal, params: { page, search: search || undefined, outcome: outcome || undefined },
  })).data;
}

export async function fetchStaffAccessHistory(page: number, search: string, outcome: string, signal?: AbortSignal) {
  return (await apiClient.get<PaginatedResponse<StaffAccessHistoryEntry>>("/account-management/staff-access-history/", {
    signal, params: { page, search: search || undefined, outcome: outcome || undefined },
  })).data;
}

export async function requestReset(account: number, reason: string, key: string, password: string, newPassword: string, rotationOnly = false) {
  return (await sensitiveClient.post<ResetRequest>("/admin-reset-requests/", {
    account, reason, idempotency_key: key, current_password: password, new_password: newPassword, rotation_only: rotationOnly,
  })).data;
}

export async function changeStaffAccess(deployment: number, account: number, operationId: string, enabled: boolean,
  reason: string, password: string) {
  return (await apiClient.post<{ id: string; outcome: string }>(`/account-management/${deployment}/staff-access/`, {
    account, operation_id: operationId, enabled, reason: reason || undefined, current_password: password,
  })).data;
}


export async function saveBulkRotationRequest(deployments: number[], reason: string, currentPassword: string, key: string) {
  return (await sensitiveClient.post<{ id: string; target_count: number }>(
    "/account-management/bulk-rotation-requests/",
    { deployments, reason, current_password: currentPassword, idempotency_key: key },
  )).data;
}

export async function fetchBulkRotations(page: number, signal?: AbortSignal) {
  return (await apiClient.get<PaginatedResponse<{ id: string; reason: string; created_at: string }>>(
    "/account-management/bulk-rotation-requests/", { params: { page }, signal },
  )).data;
}

export async function fetchBulkRotation(id: string, signal?: AbortSignal) {
  return (await apiClient.get<{ id: string; reason: string; operator: string; created_at: string; results: {
    id: string; state: string; origin: string; name: string;
    environment: import("./systems-api").DeploymentEnvironment;
    completed_at: string | null;
    session_verification: "not_measured" | "not_applicable";
  }[] }>(`/account-management/bulk-rotation-requests/${id}/`, { signal })).data;
}


const connectionNotifications = "/account-management/connection-notifications/";

export async function fetchConnectionNotifications(signal?: AbortSignal) {
  const { data } = await apiClient.get<PaginatedResponse<{
    id: number; message: string; failed: boolean; created_at: string; is_read: boolean;
  }>>(connectionNotifications, { signal });
  return data.results;
}

export async function fetchConnectionUnreadCount(signal?: AbortSignal) {
  return (await apiClient.get<{ count: number }>(connectionNotifications + "unread-count/", { signal })).data.count;
}

export async function markConnectionNotificationRead(id: number) {
  await apiClient.post(`${connectionNotifications}${id}/read/`);
}

export async function markAllConnectionNotificationsRead() {
  await apiClient.post(connectionNotifications + "mark-all-read/");
}

export async function checkBulkRotationResult(id: string, currentPassword: string) {
  return (await apiClient.post<{ state: string }>(`/account-management/bulk-rotation-result/${id}/check/`, {
    current_password: currentPassword,
  })).data;
}

export async function retryBulkRotationResult(id: string, currentPassword: string) {
  return (await apiClient.post<{ id: string }>(`/account-management/bulk-rotation-result/${id}/retry/`, {
    current_password: currentPassword,
  })).data;
}

export type AdministratorEmail = {
  id: number;
  email: string;
  label: string;
  is_active: boolean;
  is_default: boolean;
  created_by: number | null;
  created_at: string;
  updated_at: string;
};

export type AdministratorEmailInput = {
  email: string;
  label: string;
  is_active: boolean;
  current_password: string;
};

const administratorEmailsPath =
  "/account-management/administrator-emails/";

export async function fetchAdministratorEmails(signal?: AbortSignal) {
  return (await apiClient.get<AdministratorEmail[]>(
    administratorEmailsPath, { signal },
  )).data;
}

export async function createAdministratorEmail(
  fields: AdministratorEmailInput,
) {
  return (await apiClient.post<AdministratorEmail>(
    administratorEmailsPath, fields,
  )).data;
}

export async function updateAdministratorEmail(
  id: number,
  fields: Partial<AdministratorEmailInput> & {
    current_password: string;
  },
) {
  return (await apiClient.patch<AdministratorEmail>(
    `${administratorEmailsPath}${id}/`, fields,
  )).data;
}

export async function setDefaultAdministratorEmail(
  id: number,
  currentPassword: string,
) {
  return (await apiClient.post<AdministratorEmail>(
    `${administratorEmailsPath}${id}/set-default/`,
    { current_password: currentPassword },
  )).data;
}

export type AccountLookupStatus =
  | "found"
  | "not_found"
  | "ambiguous"
  | "protected"
  | "inactive"
  | "not_eligible"
  | "unsupported"
  | "not_configured"
  | "unavailable";

export type AccountLookupResult = {
  deployment_id: number;
} & (
  | {
      status: "found";
      account: {
        id: string;
        email: string;
      };
    }
  | {
      status: Exclude<AccountLookupStatus, "found">;
    }
);

export async function lookupDeploymentAccount(
  deployment: number,
  email: string,
  signal?: AbortSignal,
) {
  return (await apiClient.post<AccountLookupResult>(
    `/account-management/${deployment}/lookup-account/`,
    { email },
    { signal },
  )).data;
}

export type AlternativeRotationState =
  | "queued"
  | "checking"
  | "password_changed"
  | "failed"
  | "unavailable"
  | "needs_review";

export type AlternativeRotationResult = {
  id: string;
  deployment: number;
  email: string;
  state: AlternativeRotationState;
  reason: string;
  created_at: string;
  submitted_at: string | null;
  completed_at: string | null;
  checked_at: string | null;
};

export type AlternativeBulkRotationResult = {
  id: string;
  reason: string;
  created_at: string;
  results: (AlternativeRotationResult & {
    origin: string;
    name: string;
  })[];
};

export async function lookupAlternativeAccount(
  deployment: number,
  email: string,
  signal?: AbortSignal,
) {
  return (await apiClient.post<AccountLookupResult>(
    `/account-management/${deployment}/lookup-alternative-account/`,
    { email },
    { signal },
  )).data;
}

export async function requestAlternativeRotation(
  deployment: number,
  email: string,
  newPassword: string,
  reason: string,
  currentPassword: string,
  key: string,
) {
  return (await sensitiveClient.post<AlternativeRotationResult>(
    `/account-management/${deployment}/alternative-rotation/`,
    {
      email,
      new_password: newPassword,
      reason,
      current_password: currentPassword,
      idempotency_key: key,
    },
  )).data;
}

export async function fetchAlternativeRotations(
  page: number,
  signal?: AbortSignal,
) {
  return (await apiClient.get<
    PaginatedResponse<AlternativeRotationResult>
  >(
    "/account-management/alternative-rotation-requests/",
    { params: { page }, signal },
  )).data;
}

export async function fetchAlternativeRotation(
  id: string,
  signal?: AbortSignal,
) {
  return (await apiClient.get<AlternativeRotationResult>(
    `/account-management/alternative-rotation-requests/${id}/`,
    { signal },
  )).data;
}

export async function checkAlternativeRotation(id: string) {
  return (await sensitiveClient.post<AlternativeRotationResult>(
    `/account-management/alternative-rotation-requests/${id}/check/`,
    {},
  )).data;
}

export async function saveAlternativeBulkRotation(
  deployments: number[],
  email: string,
  reason: string,
  currentPassword: string,
  key: string,
) {
  return (await sensitiveClient.post<{
    id: string;
    target_count: number;
    requires_approval: boolean;
  }>(
    "/account-management/alternative-bulk-rotation-requests/",
    {
      deployments,
      email,
      reason,
      current_password: currentPassword,
      idempotency_key: key,
    },
  )).data;
}

export async function fetchAlternativeBulkRotations(
  page: number,
  signal?: AbortSignal,
) {
  return (await apiClient.get<PaginatedResponse<{
    id: string;
    reason: string;
    created_at: string;
  }>>(
    "/account-management/alternative-bulk-rotation-requests/",
    { params: { page }, signal },
  )).data;
}

export async function fetchAlternativeBulkRotation(
  id: string,
  signal?: AbortSignal,
) {
  return (await apiClient.get<AlternativeBulkRotationResult>(
    `/account-management/alternative-bulk-rotation-requests/${id}/`,
    { signal },
  )).data;
}

export async function checkAlternativeBulkRotationResult(
  id: string,
  currentPassword: string,
) {
  return (await sensitiveClient.post<AlternativeRotationResult>(
    `/account-management/alternative-bulk-rotation-result/${id}/check/`,
    { current_password: currentPassword },
  )).data;
}

export async function recoverRotation(
  key: string,
  mode: "shared-bulk" | "alternative-bulk" | "alternative-individual",
  signal?: AbortSignal,
) {
  return (await apiClient.get<
    | { status: "unresolved" }
    | {
        status: "found";
        id: string;
        mode: "shared-bulk" | "alternative-bulk" | "alternative-individual";
      }
  >("/account-management/rotation-recovery/", {
    params: { key, mode },
    signal,
  })).data;
}

export type PasswordVaultRecord = {
  account: number | null;
  deployment: number;
  name: string;
  administrator: string;
  origin: string;
  source: "shared-individual" | "shared-bulk" | "alternative";
  operation_id: string;
  changed_at: string;
};

export async function fetchPasswordVault() {
  return (await apiClient.get<{
    results: PasswordVaultRecord[];
  }>("/account-management/password-vault/")).data;
}

export async function unlockPasswordVault(currentPassword: string) {
  return (await sensitiveClient.post<{
    token: string;
    expires_at: string;
  }>("/account-management/password-vault/unlock/", {
    current_password: currentPassword,
  })).data;
}

export async function lockPasswordVault() {
  await sensitiveClient.post("/account-management/password-vault/lock/");
}

export async function revealVaultPassword(
  record: PasswordVaultRecord,
  unlockToken: string,
) {
  return (await sensitiveClient.post<{
    password: string;
  }>("/account-management/password-vault/reveal/", {
    account: record.account,
    operation_id: record.operation_id,
    source: record.source,
    unlock_token: unlockToken,
  })).data;
}
