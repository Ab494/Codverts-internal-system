export const TASK_STATUSES = [
  { key: "todo", label: "To do", color: "#6b7280" },
  { key: "in_progress", label: "In progress", color: "#2563eb" },
  { key: "blocked", label: "Blocked", color: "#dc2626" },
  { key: "in_review", label: "In review", color: "#d97706" },
  { key: "done", label: "Done", color: "#16a34a" },
] as const;

export const STATUS_LABEL: Record<string, string> = Object.fromEntries(
  TASK_STATUSES.map((s) => [s.key, s.label]),
);
export const STATUS_COLOR: Record<string, string> = Object.fromEntries(
  TASK_STATUSES.map((s) => [s.key, s.color]),
);

export const PRIORITY_LABEL: Record<string, string> = {
  low: "Low",
  medium: "Medium",
  high: "High",
  critical: "Critical",
};
export const PRIORITY_COLOR: Record<string, string> = {
  low: "#9ca3af",
  medium: "#3b82f6",
  high: "#f97316",
  critical: "#dc2626",
};

export const COMMENT_KINDS: Record<string, { label: string; style: string }> = {
  comment: { label: "Comment", style: "bg-gray-100 text-gray-700" },
  blocker: { label: "Blocker", style: "bg-red-100 text-red-700" },
  solution: { label: "Solution", style: "bg-green-100 text-green-700" },
};

export function shortDate(s: string | null) {
  if (!s) return "—";
  const d = new Date(s.length === 10 ? `${s}T00:00:00` : s);
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}
