import { apiClient } from "./api-client";
import { InvoiceDetail, Invoice, InvoiceItem, InvoiceType, PaginatedResponse, Payment } from "./types";

/** Renewal fields the API adds to an invoice. */
export interface InvoiceRenewalFields {
  /** The plan this invoice was generated from (renewal invoices only). */
  plan: number | null;
  /** The plan this invoice started, if any. */
  renewal_plan: number | null;
  period_start: string | null;
  period_end: string | null;
}

export interface InvoiceListParams {
  search?: string;
  unlinked?: boolean;
  client?: number;
  project?: number;
  status?: string;
  page?: number;
  page_size?: number;
  ordering?: string;
}

/** Accepts a plain search string (old call style) or a params object. */
export async function fetchInvoices(arg?: string | InvoiceListParams) {
  const params: InvoiceListParams = typeof arg === "string" ? (arg ? { search: arg } : {}) : (arg ?? {});
  const { data } = await apiClient.get<PaginatedResponse<Invoice>>("/invoices/", { params });
  return data;
}

export async function fetchInvoice(id: number) {
  const { data } = await apiClient.get<InvoiceDetail & InvoiceRenewalFields>(`/invoices/${id}/`);
  return data;
}

export interface CreateInvoicePayload {
  client: number;
  invoice_type?: InvoiceType;
  project?: number | null;
  /** Create and issue in one step. Without it the invoice is saved as a draft. */
  issue?: boolean;
  issue_date: string;
  due_date: string;
  tax_percent?: string;
  discount_percent?: string;
  notes?: string;
  items: InvoiceItem[];
}

export async function createInvoice(payload: CreateInvoicePayload) {
  const { data } = await apiClient.post<InvoiceDetail>("/invoices/", payload);
  return data;
}

export interface RecordPaymentPayload {
  invoice: number;
  amount: string;
  method: string;
  reference?: string;
  paid_on: string;
}

export async function recordPayment(payload: RecordPaymentPayload) {
  const { data } = await apiClient.post<Payment>("/payments/", payload);
  return data;
}

export async function cancelInvoice(id: number) {
  const { data } = await apiClient.post<InvoiceDetail>(`/invoices/${id}/cancel/`);
  return data;
}

export async function issueInvoice(id: number) {
  const { data } = await apiClient.post<InvoiceDetail>(`/invoices/${id}/issue/`);
  return data;
}

export async function updateInvoice(id: number, payload: Partial<CreateInvoicePayload> & { due_date?: string; notes?: string }) {
  const { data } = await apiClient.patch<InvoiceDetail>(`/invoices/${id}/`, payload);
  return data;
}

export async function deleteInvoice(id: number) {
  await apiClient.delete(`/invoices/${id}/`);
}

export async function addInvoiceItem(
  id: number,
  item: { description: string; module?: string; quantity: string; unit_price: string },
) {
  const { data } = await apiClient.post<InvoiceDetail>(`/invoices/${id}/items/`, item);
  return data;
}

export type RenewalPlanStatus = "active" | "paused" | "ended";

export interface RenewalInvoiceRef {
  id: number;
  reference: string;
  status: string;
  period_start: string | null;
  period_end: string | null;
  total: string;
}

export interface RenewalPlan {
  id: number;
  client: number;
  client_name: string;
  project: number | null;
  project_name: string;
  source_invoice: number | null;
  source_invoice_reference: string;
  name: string;
  annual_amount: string;
  increase_percent: string;
  tax_percent: string;
  covered_modules: string;
  next_renewal_date: string;
  notice_days: number;
  status: RenewalPlanStatus;
  renewal_invoices: RenewalInvoiceRef[];
}

export interface RenewalPlanPayload {
  source_invoice?: number;
  client?: number;
  project?: number | null;
  name?: string;
  annual_amount: string;
  increase_percent?: string;
  tax_percent?: string;
  covered_modules?: string;
  next_renewal_date?: string;
  notice_days?: number;
  status?: RenewalPlanStatus;
}

export interface RenewalPlanListParams {
  status?: string;
  client?: number;
  search?: string;
  page?: number;
  page_size?: number;
  ordering?: string;
}

export async function fetchRenewalPlans(params: RenewalPlanListParams = {}) {
  const { data } = await apiClient.get<PaginatedResponse<RenewalPlan>>("/renewal-plans/", { params });
  return data;
}

export async function fetchRenewalPlan(id: number) {
  const { data } = await apiClient.get<RenewalPlan>(`/renewal-plans/${id}/`);
  return data;
}

export async function createRenewalPlan(payload: RenewalPlanPayload) {
  const { data } = await apiClient.post<RenewalPlan>("/renewal-plans/", payload);
  return data;
}

export async function updateRenewalPlan(id: number, payload: Partial<RenewalPlanPayload>) {
  const { data } = await apiClient.patch<RenewalPlan>(`/renewal-plans/${id}/`, payload);
  return data;
}

export async function deleteRenewalPlan(id: number) {
  await apiClient.delete(`/renewal-plans/${id}/`);
}

/** Creates the next draft renewal invoice now. */
export async function generateRenewal(id: number) {
  const { data } = await apiClient.post<InvoiceDetail>(`/renewal-plans/${id}/generate/`);
  return data;
}

export async function generateDueRenewals() {
  const { data } = await apiClient.post<{ generated: { id: number; reference: string; plan: number }[] }>(
    "/renewal-plans/generate-due/",
  );
  return data;
}
