import { apiClient } from "./api-client";
import type { HireOptions } from "./people-api";

export const changeKinds = {
  promotion: "Promotion",
  transfer: "Department transfer",
  position: "Position assignment",
  supervisor: "Supervisor change",
  employment_type: "Employment type change",
};

export type Kind = keyof typeof changeKinds;
export type Field = Exclude<Kind, "promotion" | "transfer"> | "department";

interface Options extends Pick<HireOptions, "departments" | "positions"> {
  effective_from: string;
  supervisors: { id: number; name: string; employee_id: string }[];
  employment_types: Record<string, string>;
}

export interface Proposal {
  effective_from: string;
  base_record_id: number;
  department?: number;
  position?: number;
  supervisor?: number | null;
  employment_type?: string;
}

interface Snapshot {
  department_name: string;
  job_title: string;
  supervisor_name: string;
  employment_type: string;
  status: string;
  position: number | null;
  supervisor: number | null;
  department: number | null;
}

export interface Comparison {
  effective_from: string;
  base_record_id: number;
  before: Snapshot;
  after: Snapshot;
  changed_fields: Field[];
  warnings: string[];
  next_record_on: string | null;
}

const root = (id: string) => "/people/employees/" + id + "/employment-";

export async function changeOptions(id: string, day: string, signal: AbortSignal) {
  const { data } = await apiClient.get<Options>(root(id) + "options/", {
    params: { effective_from: day || undefined }, signal,
  });
  return data;
}

export async function compareChange(id: string, proposal: Proposal, signal: AbortSignal) {
  const { data } = await apiClient.post<Comparison>(root(id) + "preview/", proposal, { signal });
  return data;
}

export async function createChange(id: string, input: {
  kind: Kind; proposal: Proposal; justification: string; document_ids: number[];
}) {
  const { data } = await apiClient.post<{ reference: string; version: number }>(root(id) + "drafts/", input);
  return data;
}
