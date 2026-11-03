/** Shared display formatting, so no page redefines these. */

const DATE = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit",
  month: "short",
  year: "numeric",
});

const DATE_TIME = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export function formatDate(value?: string | null): string {
  if (!value) return "-";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? "-" : DATE.format(d);
}

export function formatDateTime(value?: string | null): string {
  if (!value) return "-";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? "-" : DATE_TIME.format(d);
}

export function initials(name: string): string {
  return name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join("");
}

/** "clients.Client" -> "Clients / Client" for audit log display. */
export function modelLabel(label: string): string {
  const [app, model] = label.split(".");
  if (!model) return label;
  const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
  return `${cap(app)} / ${model}`;
}

export function formatMoney(value: string | number | null | undefined): string {
  const n = Number(value);
  if (!Number.isFinite(n)) return "KES 0";
  return `KES ${n.toLocaleString("en-KE", { maximumFractionDigits: 0 })}`;
}
