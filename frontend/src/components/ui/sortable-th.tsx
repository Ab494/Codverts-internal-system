import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { cn } from "@/lib/cn";

/** `ordering` is the DRF value: "email" ascending, "-email" descending. */
export function SortableTh({
  label,
  field,
  ordering,
  onSort,
  className,
}: {
  label: string;
  field: string;
  ordering: string;
  onSort: (next: string) => void;
  className?: string;
}) {
  const asc = ordering === field;
  const desc = ordering === `-${field}`;
  const Icon = asc ? ArrowUp : desc ? ArrowDown : ArrowUpDown;
  return (
    <th
      className={cn("px-4 py-3 font-medium", className)}
      aria-sort={asc ? "ascending" : desc ? "descending" : "none"}
    >
      <button
        type="button"
        onClick={() => onSort(asc ? `-${field}` : field)}
        className="inline-flex items-center gap-1.5 hover:text-ink"
      >
        {label}
        <Icon className={cn("h-3.5 w-3.5", asc || desc ? "text-brand-600" : "text-gray-300")} aria-hidden="true" />
      </button>
    </th>
  );
}
