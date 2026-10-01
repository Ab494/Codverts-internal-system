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