export const groups = {
  hr: "HR", handover: "Handover", administration: "Administration", it: "IT", finance: "Finance",
};
export type Group = keyof typeof groups;
export type TemplateItem = { title: string; group: Group; required: boolean };
export type TemplateRow = { id: number; name: string; assigned: number; task_count: number; is_active: boolean; updated_at: string | null };
export type Template = TemplateRow & { items: TemplateItem[] };
export type Employee = { id: number; employee_id: string; name: string };
export type Task = TemplateItem & {
  id: number; owner: number | null; owner_name: string; due_date: string | null;
  notes: string; completed_at: string | null;
};
export type ExitCase = {
  id: number;
  employee_name: string;
  employee_id: string;
  job_title: string;
  department: string;
  last_working_day: string;
  reason: string;
  status: "open" | "completed" | "cancelled";
  template_name: string;
  tasks: Task[];
};
export type CaseDetail = ExitCase & {
  created_at: string;
  supervisor_name: string;
  events: { id: number; actor_name: string; action: string; task_title: string; note: string; created_at: string }[];
  documents: { id: number; original_name: string; created_at: string }[];
};
export const endpoint = "/people/offboarding/";
