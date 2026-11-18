import { apiClient } from "./api-client";
import { Lead, Opportunity, PaginatedResponse, Quotation, QuotationItem, SalesOrder } from "./types";

// Leads
export async function fetchLeads(search?: string) {
  const { data } = await apiClient.get<PaginatedResponse<Lead>>("/leads/", {
    params: search ? { search } : undefined,
  });
  return data;
}

export interface CreateLeadPayload {
  company_name: string;
  contact_name?: string;
  email?: string;
  phone?: string;
  source?: string;
  notes?: string;
}

export async function createLead(payload: CreateLeadPayload) {
  const { data } = await apiClient.post<Lead>("/leads/", payload);
  return data;
}

export interface ConvertLeadPayload {
  opportunity_name: string;
  estimated_value?: string;
  industry?: string;
}

export async function convertLead(leadId: number, payload: ConvertLeadPayload) {
  const { data } = await apiClient.post(`/leads/${leadId}/convert/`, payload);
  return data as { client_id: number; client_name: string; opportunity_id: number };
}

// Opportunities
export async function fetchOpportunities() {
  const { data } = await apiClient.get<PaginatedResponse<Opportunity>>("/opportunities/");
  return data;
}

export async function fetchOpportunity(id: number) {
  const { data } = await apiClient.get<Opportunity>(`/opportunities/${id}/`);
  return data;
}

// Quotations
export async function fetchQuotations(opportunityId?: number) {
  const { data } = await apiClient.get<PaginatedResponse<Quotation>>("/quotations/", {
    params: opportunityId ? { opportunity: opportunityId } : undefined,
  });
  return data;
}

export interface CreateQuotationPayload {
  opportunity: number;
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

export async function updateQuotationStatus(quotationId: number, status: string) {
  const { data } = await apiClient.patch<Quotation>(`/quotations/${quotationId}/`, { status });
  return data;
}

export interface CreateOpportunityPayload {
  client: number;
  name: string;
  estimated_value?: string;
  probability_percent?: number;
  expected_close_date?: string;
}

export async function createOpportunity(payload: CreateOpportunityPayload) {
  const { data } = await apiClient.post<Opportunity>("/opportunities/", payload);
  return data;
}

export interface SalesOrderListParams {
  search?: string;
  status?: string;
  page?: number;
  page_size?: number;
  ordering?: string;
}

/** Paged, filtered, sorted list for the register. fetchSalesOrders above is left as it was. */
export async function fetchSalesOrderPage(params: SalesOrderListParams = {}) {
  const { data } = await apiClient.get<PaginatedResponse<SalesOrder>>("/sales-orders/", { params });
  return data;
}
