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

export interface ProjectMember {
  id: number;
  project: number;
  user: number;
  user_name: string;
  role: string;
  joined_at: string;
}

export interface Project {
  id: number;
  name: string;
  slug: string;
  client: number;
  client_name: string;
  status: "planning" | "active" | "on_hold" | "completed" | "cancelled";
  priority: "low" | "medium" | "high" | "critical";
  project_manager: number | null;
  project_manager_name: string;
  system: number | null;
  system_name: string;
  kind: "custom" | "saas";
  based_on: number | null;
  based_on_name: string;
  module_count: number;
  deployment_count: number;
  deadline: string | null;
  updated_at: string;
}

export interface ProjectDetail extends Project {
  sales_order: number | null;
  sales_order_reference: string;
  description: string;
  start_date: string | null;
  completed_at: string | null;
  repository_url: string;
  linear_project_url: string;
  production_url: string;
  requirements: string;
  technologies: number[];
  technology_names: string[];
  project_members: ProjectMember[];
  system: number | null;
  system_name: string;
  task_total: number | null;
  task_done: number | null;
  created_at: string;
}

export type InvoiceType = "new_system" | "upgrade" | "server_renewal" | "other";

export interface InvoiceItem {
  id?: number;
  description: string;
  module?: string;
  quantity: string;
  unit_price: string;
  sort_order: number;
  line_total?: string;
}

export interface Payment {
  id: number;
  invoice: number;
  amount: string;
  method: string;
  reference: string;
  paid_on: string;
  notes: string;
  created_at: string;
}

export interface Invoice {
  id: number;
  reference: string;
  client: number;
  client_name: string;
  status: "draft" | "unpaid" | "partly_paid" | "paid" | "overdue" | "cancelled";
  invoice_type: InvoiceType;
  issue_date: string;
  due_date: string;
  total: string;
  amount_paid: string;
  balance_due: string;
}

export interface InvoiceDetail extends Invoice {
  client_email: string;
  client_phone: string;
  client_address: string;
  client_website: string;
  project: number | null;
  project_name: string;
  sales_order: number | null;
  tax_percent: string;
  discount_percent: string;
  notes: string;
  items: InvoiceItem[];
  payments: Payment[];
  subtotal: string;
  discount_amount: string;
  tax_amount: string;
}

export interface RoleBrief {
  id: number;
  name: string;
  slug: string;
}

export interface Role extends RoleBrief {
  description: string;
  is_system: boolean;
  user_count: number;
  permissions: string[];
}

export interface PermissionGroup {
  module: string;
  label: string;
  actions: { code: string; label: string }[];
}

export interface AdminUser {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  phone: string;
  is_active: boolean;
  is_superuser: boolean;
  roles: RoleBrief[];
  date_joined: string;
  last_login: string | null;
}

export interface Department {
  id: number;
  name: string;
  slug: string;
  description: string;
  head: number | null;
  head_name: string;
  employee_count: number;
  created_at: string;
  updated_at: string;
}

export interface AuditLog {
  id: number;
  actor: number | null;
  actor_email: string;
  action: string;
  model_label: string;
  object_id: string;
  object_repr: string;
  changes: Record<string, unknown> | null;
  ip_address: string | null;
  created_at: string;
}

export interface Skill {
  id: number;
  name: string;
}

export interface TeamMember {
  id: number;
  user: number;
  full_name: string;
  email: string;
  phone: string;
  employee_id: string;
  job_title: string;
  department: number | null;
  department_name: string;
  supervisor: number | null;
  supervisor_name: string;
  specialization: string;
  github_url: string;
  skills: Skill[];
  employment_type: string;
  employment_status: string;
  date_hired: string | null;
}

export interface TeamProject {
  id: number;
  name: string;
  slug: string;
  status: string;
  role: string;
}

export interface TeamAssessment {
  id: number;
  employee: number;
  employee_name: string;
  title: string;
  assessment_type: string;
  score: number | null;
  notes: string;
  assessed_by: number | null;
  assessed_by_name: string;
  assessed_on: string;
  created_at: string;
}

export interface TeamActivity {
  id: number;
  action: string;
  model_label: string;
  object_repr: string;
  created_at: string;
}

export interface TeamMemberDetail extends TeamMember {
  can_view_private: boolean;
  projects: TeamProject[];
  assessments: TeamAssessment[];
  recent_activity: TeamActivity[];
}

export interface ProjectTechnicalRecord {
  id: number;
  project: number;
  project_name: string;
  domain_name: string;
  application_url: string;
  staging_url: string;
  hosting_provider: string;
  hosting_panel: string;
  server_name: string;
  server_ip: string | null;
  technology_stack: string;
  database: string;
  deployment_method: string;
  documentation: string;
  documentation_url: string;
  credentials_reference: string;
  credentials_holder: number | null;
  credentials_holder_name: string;
  updated_by: number | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectAccess {
  id: number;
  project: number;
  project_name: string;
  access_type: string;
  label: string;
  url: string;
  host: string;
  username: string;
  credentials_reference: string;
  received_from: string;
  received_on: string | null;
  received_via: string;
  verified_on: string | null;
  notes: string;
  has_secret: boolean;
  secret_updated_at: string | null;
  in_handover: boolean;
  handed_over_at: string | null;
  handed_over_to: number | null;
  handed_over_to_name: string;
  updated_at: string;
}

export interface ProjectHandover {
  id: number;
  project: number;
  project_name: string;
  from_user: number | null;
  from_user_name: string;
  received_by: number | null;
  received_by_name: string;
  handover_date: string | null;
  status: "draft" | "handed_over" | "accepted" | "returned";
  handed_over_at: string | null;
  accepted_at: string | null;
  return_note: string;
  access_received: boolean;
  source_code_received: boolean;
  database_received: boolean;
  documentation_received: boolean;
  verified_working: boolean;
  notes: string;
}

export interface ProjectTask {
  id: number;
  project: number;
  project_name: string;
  title: string;
  description: string;
  assignee: number | null;
  assignee_name: string;
  status: "todo" | "in_progress" | "blocked" | "in_review" | "done";
  priority: "low" | "medium" | "high" | "critical";
  due_date: string | null;
  progress: number;
  completed_at: string | null;
  is_overdue: boolean;
  comment_count: number;
  can_edit: boolean;
  can_update_status: boolean;
  created_at: string;
  updated_at: string;
}

export interface ProjectTaskComment {
  id: number;
  task: number;
  kind: "comment" | "blocker" | "solution";
  body: string;
  author: number | null;
  author_name: string;
  created_at: string;
}

export interface System {
  id: number;
  name: string;
  kind: "custom" | "saas";
  status: "in_development" | "active" | "retired";
  description: string;
  owner: number | null;
  owner_name: string;
  repository_url: string;
  module_count: number;
  deployment_count: number;
  created_at: string;
  updated_at: string;
}

export interface SystemModule {
  id: number;
  system: number;
  system_name: string;
  name: string;
  description: string;
  status: "planned" | "in_progress" | "live";
  owner: number | null;
  owner_name: string;
}

export interface Deployment {
  id: number;
  system: number;
  system_name: string;
  client: number;
  client_name: string;
  status: "active" | "suspended" | "decommissioned";
  environment_url: string;
  host: string;
  started_on: string | null;
  plan: string;
  monthly_price: string | null;
  notes: string;
}
