import { apiClient } from "./api-client";
import type { PaginatedResponse } from "./types";

export interface PositionRow {
  id: number;
  title: string;
  position_code: string;
  department: number | null;
  department_name: string | null;
  description: string;
  is_active: boolean;
  current_assignments: number;
  authorized_headcount: number | null;
  vacant: number | null;
  over_capacity: number | null;
  as_of: string;
  updated_at: string;
  capacity_version: number;
  projection?: {
    project_on: string;
    incoming: number;
    outgoing: number;
    occupied: number;
    vacant: number | null;
    over_capacity: number | null;
  } | null;
}

export interface PositionFilters {
  search: string;
  department: string;
  status: string;
  assigned: string;
}

export async function fetchPositions(page: number, filters: PositionFilters, signal: AbortSignal, projectOn = "") {
  const globalOnly = filters.department === "global";
  const { data } = await apiClient.get<PaginatedResponse<PositionRow>>("/people/positions/", {
    signal,
    params: {
      page,
      project_on: projectOn || undefined,
      search: filters.search.trim() || undefined,
      scope: globalOnly ? "global" : undefined,
      department: globalOnly ? undefined : filters.department || undefined,
      status: filters.status || undefined,
      assigned: filters.assigned || undefined,
    },
  });
  if (projectOn && data.results.some((row) => row.projection?.project_on !== projectOn)) {
    throw new Error("The forecast date did not match the requested date. Refresh and try again.");
  }
  return data;
}

export interface NewPosition {
  title: string;
  department: number | null;
  description: string;
}

export async function createPosition(input: NewPosition) {
  const { data } = await apiClient.post<PositionRow>("/people/positions/add/", input);
  return data;
}

export async function fetchPositionDepartments(signal: AbortSignal) {
  const { data } = await apiClient.get<{ departments: { id: number; name: string }[] }>(
    "/people/positions/departments/", { signal },
  );
  return data;
}

export type PositionAction = "edit" | "deactivate" | "reactivate";

export async function changePosition({
  row, action, reason, changes,
}: {
  row: PositionRow;
  action: PositionAction;
  reason: string;
  changes: Partial<NewPosition>;
}) {
  const { data } = await apiClient.post<PositionRow>(`/people/positions/${row.id}/${action}/`, {
    ...(action === "edit" ? changes : {}),
    updated_at: row.updated_at,
    reason: reason.trim(),
  });
  return data;
}

export interface CapacityRevision {
  version: number;
  authorized_headcount: number | null;
  reason: string;
  recorded_by: number;
  recorded_by_name?: string;
  recorded_at: string;
}

export async function fetchCapacityHistory(id: number, page: number, signal: AbortSignal) {
  const { data } = await apiClient.get<PaginatedResponse<CapacityRevision>>(
    `/people/positions/${id}/capacity-history/`, { params: { page }, signal },
  );
  return data;
}

export async function saveCapacity(input: {
  id: number;
  version: number;
  headcount: number | null;
  reason: string;
}) {
  const { data } = await apiClient.post<CapacityRevision>(`/people/positions/${input.id}/capacity/`, {
    version: input.version,
    authorized_headcount: input.headcount,
    reason: input.reason.trim(),
  });
  return data;
}

export interface PositionAssignment {
  employee: number;
  staff_number: string;
  name: string;
  department: string | null;
  status: string;
  employment_type: string;
  assigned_since: string;
  next_move?: string | null;
  move_date?: string | null;
}

export async function fetchPositionAssignments(id: number, page: number, signal: AbortSignal) {
  const { data } = await apiClient.get<PaginatedResponse<PositionAssignment>>(
    `/people/positions/${id}/assignments/`, { params: { page }, signal },
  );
  return data;
}
