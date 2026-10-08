import { apiClient } from "./api-client";
import { InvoiceDetail, Invoice, InvoiceItem, PaginatedResponse, Payment } from "./types";

export async function fetchInvoices(search?: string) {
  const { data } = await apiClient.get<PaginatedResponse<Invoice>>("/invoices/", {
    params: search ? { search } : undefined,
  });
  return data;
}

export async function fetchInvoice(id: number) {
  const { data } = await apiClient.get<InvoiceDetail>(`/invoices/${id}/`);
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
