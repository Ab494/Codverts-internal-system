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

export interface SavedRevision {
  number: number;
  kind: Kind;
  justification: string;
  effective_from: string;
  proposal: Proposal;
  comparison: Comparison;
  document_ids: number[];
  created_at: string;
}

export interface ReviewEvent {
  number: number;
  reviewer: string;
  is_reviewer: boolean;
  skipped_primary: boolean;
  submitted_at: string;
  decision: {
    outcome: "approved" | "rejected" | "returned" | "withdrawn";
    decided_at: string;
    comment: string;
  } | null;
}

export interface RequestDetail {
  version: number;
  reference: string;
  workflow_status: string;
  revisions: SavedRevision[];
  history?: ReviewEvent[];
}

export const draftPath = (employee: number, request: number) => root(String(employee)) + "drafts/" + request + "/";

export async function requestDetails(employee: number, request: number, submission: number | null,
  own: boolean, signal: AbortSignal): Promise<RequestDetail> {
  const draft = own ? (await apiClient.get<RequestDetail>(draftPath(employee, request), { signal })).data : null;
  if (!submission) {
    if (draft) return draft;
    throw new Error("This request has no visible submission.");
  }
  const { data } = await apiClient.get<{
    reference: string; version: number; state: string; revision: SavedRevision; history: ReviewEvent[];
  }>(`/people/employment-reviews/${submission}/`, { signal });
  if (draft && (draft.reference !== data.reference || draft.version !== data.version ||
      draft.revisions[0]?.number !== data.revision.number || (draft.workflow_status !== "cancelled" && draft.workflow_status !== data.state))) {
    throw new Error("Request changed. Refresh the register.");
  }
  return { reference: data.reference, version: data.version, revisions: draft?.revisions ?? [data.revision],
    workflow_status: draft?.workflow_status ?? data.state, history: data.history };
}

export async function reviseChange(employee: number, request: number, version: number,
  input: Parameters<typeof createChange>[1]) {
  return (await apiClient.put<{reference: string; version: number}>(
    draftPath(employee, request), { ...input, version },
  )).data;
}
