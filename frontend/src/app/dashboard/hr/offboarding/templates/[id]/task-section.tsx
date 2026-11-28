import type { ReactNode } from "react";
import { ChevronDown } from "lucide-react";

import { Badge } from "@/components/ui/badge";

export function TaskSection({ department, count, open, children }: {
  department: string;
  count: number;
  open: boolean;
  children: ReactNode;
}) {
  return (
    <details open={open} className="group rounded-control border border-line">
      <summary className="flex cursor-pointer list-none items-center gap-2 rounded-control bg-gray-100/70 px-3 py-2 text-sm font-semibold">
        <span>{department}</span>
        <Badge tone="neutral">{count} {count === 1 ? "task" : "tasks"}</Badge>
        <ChevronDown size={16} className="ml-auto text-muted transition-transform group-open:rotate-180" aria-hidden="true" />
      </summary>
      {count === 0 && <p className="px-3 py-2 text-sm text-muted">No tasks in this department.</p>}
      {children}
    </details>
  );
}
