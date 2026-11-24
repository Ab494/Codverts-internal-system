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
