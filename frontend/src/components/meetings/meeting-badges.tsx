import { Badge } from "@/components/ui/badge";
import { StatusBadge } from "@/components/ui/status-badge";

const STATUS_TONE = { scheduled: "info", completed: "success", cancelled: "danger" } as const;
const INVITE_TONE = { pending: "warning", accepted: "success", declined: "danger" } as const;

export function MeetingStatusBadge({ status }: { status: keyof typeof STATUS_TONE }) {
  return (
    <Badge solid tone={STATUS_TONE[status] ?? "neutral"}>
      {status.charAt(0).toUpperCase() + status.slice(1)}
    </Badge>
  );
}

export function InviteBadge({ status }: { status: keyof typeof INVITE_TONE }) {
  return (
    <Badge solid tone={INVITE_TONE[status] ?? "neutral"}>
      {status.charAt(0).toUpperCase() + status.slice(1)}
    </Badge>
  );
}

export function PriorityBadge({ priority }: { priority: string }) {
  return <StatusBadge status={priority} />;
}
