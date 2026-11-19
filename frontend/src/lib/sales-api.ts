import { apiClient } from "./api-client";
import { PaginatedResponse, Quotation, QuotationItem, SalesOrder } from "./types";

// Quotations
export async function fetchQuotations(clientId?: number) {
  const { data } = await apiClient.get<PaginatedResponse<Quotation>>("/quotations/", {
    params: clientId ? { client: clientId } : undefined,
  });
  return data;
}

export interface CreateQuotationPayload {
  client: number;
  issue_date: string;
  valid_until?: string;
  tax_percent?: string;
  discount_percent?: string;
  notes?: string;
  items: QuotationItem[];
}

export async function createQuotation(payload: CreateQuotationPayload) {
  const { data } = await apiClient.post<Quotation>("/quotations/", payload);
  return data;
}

export async function updateQuotationStatus(quotationId: number, status: string) {
  const { data } = await apiClient.patch<Quotation>(`/quotations/${quotationId}/`, { status });
  return data;
}

// Sales Orders
export interface CreateSalesOrderPayload {
  quotation: number;
  client: number;
  order_date: string;
  salesperson?: number;
  account_manager?: number;
}

export async function createSalesOrder(payload: CreateSalesOrderPayload) {
  const { data } = await apiClient.post<SalesOrder>("/sales-orders/", payload);
  return data;
}

export async function fetchSalesOrders() {
  const { data } = await apiClient.get<PaginatedResponse<SalesOrder>>("/sales-orders/");
  return data;
}

export interface SalesOrderListParams {
  search?: string;
  status?: string;
  page?: number;
  page_size?: number;
  ordering?: string;
}

/** Paged, filtered, sorted list for the register. */
export async function fetchSalesOrderPage(params: SalesOrderListParams = {}) {
  const { data } = await apiClient.get<PaginatedResponse<SalesOrder>>("/sales-orders/", { params });
  return data;
}
