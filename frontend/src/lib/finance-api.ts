import { apiClient } from "./api-client";
import { InvoiceDetail, Invoice, InvoiceItem, InvoiceType, PaginatedResponse, Payment } from "./types";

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
  const { data } = await apiClient.get<InvoiceDetail>(`/invoices/${id}/`);
  return data;
}

export interface CreateInvoicePayload {
  client: number;
  invoice_type?: InvoiceType;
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

export interface CreateInvoiceFromProjectPayload {
  project: number;
  issue_date: string;
  due_date: string;
  items: InvoiceItem[];
}

export async function createInvoiceFromProject(payload: CreateInvoiceFromProjectPayload) {
  const { data } = await apiClient.post<InvoiceDetail>("/invoices/from-project/", payload);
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
  const { data } = await apiClient.patch<InvoiceDetail>(`/invoices/${id}/`, { status: "cancelled" });
  return data;
}
