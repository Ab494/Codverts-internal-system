import type { InvoiceType } from "./types";

export const INVOICE_TYPE_LABELS: Record<InvoiceType, string> = {
  new_system: "New project",
  upgrade: "Upgrade",
  server_renewal: "Server renewal",
  annual_renewal: "Annual renewal",
  other: "Other",
};
