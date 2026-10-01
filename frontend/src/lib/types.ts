export interface Client {
  id: number;
  name: string;
  slug: string;
  status: "lead" | "active" | "inactive" | "archived";
  industry: string;
  account_manager: number | null;
  account_manager_name: string;
  updated_at: string;
}

export interface ClientDetail extends Client {
  website: string;
  email: string;
  phone: string;
  address: string;
  notes: string;
  created_by: number | null;
  contacts: ClientContact[];
  created_at: string;
}

export interface ClientContact {
  id: number;
  client: number;
  first_name: string;
  last_name: string;
  job_title: string;
  email: string;
  phone: string;
  is_primary: boolean;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
export interface Lead {
  id: number;
  company_name: string;
  contact_name: string;
  email: string;
  phone: string;
  source: string;
  status: "new" | "contacted" | "qualified" | "disqualified" | "converted";
  assigned_to: number | null;
  assigned_to_name: string;
  notes: string;
  converted_client: number | null;
  created_at: string;
  updated_at: string;
}

export interface Opportunity {
  id: number;
  client: number;
  client_name: string;
  name: string;
  stage: "qualification" | "proposal" | "negotiation" | "won" | "lost";
  estimated_value: string | null;
  probability_percent: number;
  expected_close_date: string | null;
  salesperson: number | null;
  salesperson_name: string;
  lost_reason: string;
  created_at: string;
  updated_at: string;
}

export interface QuotationItem {
  id?: number;
  description: string;
  quantity: string;
  unit_price: string;
  sort_order: number;
  line_total?: string;
}

export interface Quotation {
  id: number;
  opportunity: number;
  opportunity_name: string;
  reference: string;
  status: "draft" | "sent" | "accepted" | "rejected" | "expired";
  issue_date: string;
  valid_until: string | null;
  tax_percent: string;
  discount_percent: string;
  notes: string;
  items: QuotationItem[];
  subtotal: string;
  discount_amount: string;
  tax_amount: string;
  total: string;
  created_at: string;
  updated_at: string;
}

export interface SalesOrder {
  id: number;
  quotation: number;
  quotation_reference: string;
  client: number;
  client_name: string;
  reference: string;
  status: "pending" | "confirmed" | "in_progress" | "completed" | "cancelled";
  order_date: string;
  salesperson: number | null;
  account_manager: number | null;
  total_value: string;
  created_at: string;
  updated_at: string;
}
