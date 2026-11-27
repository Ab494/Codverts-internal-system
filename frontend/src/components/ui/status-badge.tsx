import { Badge } from "./badge";

type Tone = "neutral" | "brand" | "success" | "warning" | "danger" | "info";

/** One place that decides which colour a status gets, across every page. */
const STATUS_TONES: Record<string, Tone> = {
  // success
  active: "success",
  paid: "success",
  completed: "success",
  confirmed: "success",
  qualified: "success",
  converted: "success",
  approved: "success",
  // info
  lead: "info",
  new: "info",
  contacted: "info",
  planning: "info",
  in_progress: "info",
  medium: "info",
  // warning
  unpaid: "warning",
  partly_paid: "warning",
  pending: "warning",
  on_hold: "warning",
  on_leave: "warning",
  waiting_for_approval: "warning",
  sent_back: "warning",
  high: "warning",
  // danger
  overdue: "danger",
  cancelled: "danger",
  disqualified: "danger",
  archived: "danger",
  critical: "danger",
  // neutral
  inactive: "neutral",
  retired: "neutral",
  terminated: "neutral",
  planned: "neutral",
  in_development: "info",
  live: "success",
  suspended: "warning",
  decommissioned: "danger",
  draft: "neutral",
  low: "neutral",
  // quotations
  accepted: "success",
  sent: "info",
  rejected: "danger",
  expired: "warning",
};

const STATUS_LABELS: Record<string, string> = {
  active: "Active",
  on_leave: "On leave",
  suspended: "Suspended",
  terminated: "Employment ended",
  waiting_for_approval: "Waiting for approval",
  approved: "Approved",
  paid: "Paid",
  sent_back: "Sent back",
};

function toLabel(value: string): string {
  const spaced = value.replace(/_/g, " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

export function StatusBadge({ status, className }: { status: string; className?: string }) {
  return (
    <Badge solid tone={STATUS_TONES[status] ?? "neutral"} className={className}>
      {STATUS_LABELS[status] ?? toLabel(status)}
    </Badge>
  );
}
