import { apiClient } from "./api-client";

export interface DashboardSummary {
  clients?: { total: number; active: number };
  sales?: {
    open_leads: number;
    quotations_pending: number;
    open_orders: number;
    open_orders_value: string;
  };
  projects?: {
    active: number;
    on_hold: number;
    recent: {
      id: number;
      name: string;
      client_name: string;
      status: string;
      priority: string;
      deadline: string | null;
    }[];
  };
  finance?: {
    outstanding_count: number;
    outstanding_balance: string;
    overdue_count: number;
    revenue_by_month: { month: string; total: string }[];
    recent_invoices: {
      id: number;
      reference: string;
      client_name: string;
      status: string;
      total: string;
      balance_due: string;
    }[];
  };
  team?: { total: number };
  users?: { active: number; signed_in_7d: number };
  handovers?: { waiting_for_me: number };
  tasks?: {
    can_open: boolean;
    team_overdue?: number;
    mine: {
      open: number;
      due_today: number;
      due_week: number;
      overdue: number;
      blocked: number;
      recent: {
        id: number;
        title: string;
        project_name: string;
        status: string;
        priority: string;
        due_date: string | null;
        progress: number;
        is_overdue: boolean;
      }[];
    };
  };
  recent_activity?: {
    id: number;
    action: string;
    model_label: string;
    object_repr: string;
    actor: string | null;
    created_at: string;
  }[];
}

export async function fetchDashboardSummary() {
  const { data } = await apiClient.get<DashboardSummary>("/dashboard/summary/");
  return data;
}
