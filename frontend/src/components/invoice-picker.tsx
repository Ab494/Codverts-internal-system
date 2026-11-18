"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchInvoices } from "@/lib/finance-api";
import { formatMoney } from "@/lib/format";
import type { Invoice } from "@/lib/types";
import { Field, Select } from "@/components/ui/field";

/**
 * Pick an invoice that is not yet linked to a system.
 * `value` is the invoice id as a string ("" = none). `onPick` also receives the whole invoice,
 * so a form can fill in the client. Pass `clientId` to narrow the list to one client's invoices.
 * Roles that cannot read invoices simply do not see the picker.
 */
export function InvoicePicker({
  value,
  onChange,
  onPick,
  clientId,
  label = "Invoice",
  required = false,
}: {
  value: string;
  onChange: (next: string) => void;
  onPick?: (invoice: Invoice | null) => void;
  clientId?: string | number;
  label?: string;
  required?: boolean;
}) {
  const { data, isError } = useQuery({
    queryKey: ["invoices", "unlinked", clientId ?? null],
    queryFn: () =>
      fetchInvoices({
        unlinked: true,
        client: clientId ? Number(clientId) : undefined,
        page_size: 100,
        ordering: "-issue_date",
      }),
  });

  if (isError) return null;

  const options = (data?.results ?? []).filter((i) => i.status !== "cancelled");

  function handleChange(next: string) {
    onChange(next);
    onPick?.(options.find((i) => String(i.id) === next) ?? null);
  }

  return (
    <Field label={label}>
      <Select value={value} required={required} onChange={(e) => handleChange(e.target.value)}>
        <option value="">No invoice yet</option>
        {options.map((inv) => (
          <option key={inv.id} value={inv.id}>
            {inv.reference} · {inv.client_name} · {formatMoney(inv.total)}
          </option>
        ))}
      </Select>
      {data && options.length === 0 && (
        <p className="mt-1 text-xs text-muted">No unlinked invoices{clientId ? " for this client" : ""}.</p>
      )}
    </Field>
  );
}
