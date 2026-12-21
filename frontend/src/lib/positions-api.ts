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
}

export interface PositionFilters {
  search: string;
  department: string;
  status: string;
  assigned: string;
}

export async function fetchPositions(page: number, filters: PositionFilters, signal: AbortSignal) {
  const globalOnly = filters.department === "global";
  const { data } = await apiClient.get<PaginatedResponse<PositionRow>>("/people/positions/", {
    signal,
    params: {
      page,
      search: filters.search.trim() || undefined,
      scope: globalOnly ? "global" : undefined,
      department: globalOnly ? undefined : filters.department || undefined,
      status: filters.status || undefined,
      assigned: filters.assigned || undefined,
    },
  });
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
