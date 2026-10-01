import { apiClient } from "./api-client";
import { Lead, Opportunity, PaginatedResponse, Quotation, QuotationItem } from "./types";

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