"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/status-badge";
import { InvoicePicker } from "@/components/invoice-picker";
import { fetchInvoices } from "@/lib/finance-api";
import { formatMoney } from "@/lib/format";
import { apiErrorText, updateProject } from "@/lib/projects-api";

/** Invoices linked to a system, with a picker to link another one. Hidden for roles that cannot read invoices. */
export function ProjectInvoices({
  projectId,
  clientId,
  kind,
}: {
  projectId: number;
  clientId?: number | null;
  kind: "custom" | "saas";
}) {
  const queryClient = useQueryClient();
  const [pick, setPick] = useState("");
  const [error, setError] = useState("");

  const { data, isError } = useQuery({
    queryKey: ["invoices", "project", projectId],
    queryFn: () => fetchInvoices({ project: projectId, page_size: 20, ordering: "-issue_date" }),
  });

  const link = useMutation({
    mutationFn: () => updateProject(projectId, { invoice: Number(pick) }),
    onSuccess: () => {
      setPick("");
      setError("");
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
      queryClient.invalidateQueries({ queryKey: ["project", projectId] });
    },
    onError: (e) => setError(apiErrorText(e)),
  });

  if (isError) return null;
  const rows = data?.results ?? [];

  return (
    <Card>
      <h2 className="mb-3 text-[17px] font-semibold text-ink">Invoices</h2>
      {rows.length === 0 ? (
        <p className="text-[15px] text-muted">No invoice linked yet.</p>
      ) : (
        <ul className="divide-y divide-line">
          {rows.map((inv) => (
            <li key={inv.id} className="flex items-center justify-between gap-3 py-2.5 text-[15px]">
              <Link href={`/dashboard/invoices/${inv.id}`} className="font-medium text-ink hover:underline">
                {inv.reference}
              </Link>
              <span className="flex items-center gap-2">
                <StatusBadge status={inv.status} className="text-[13px]" />
                <span className="tabular-nums text-gray-600">{formatMoney(inv.balance_due)}</span>
              </span>
            </li>
          ))}
        </ul>
      )}

      <div className="mt-4 space-y-2 border-t border-line pt-4">
        <InvoicePicker
          label="Link an invoice"
          value={pick}
          onChange={setPick}
          clientId={kind === "custom" && clientId ? clientId : undefined}
        />
        {pick && (
          <Button size="sm" disabled={link.isPending} onClick={() => link.mutate()}>
            {link.isPending ? "Linking…" : "Link invoice"}
          </Button>
        )}
        {error && <p className="text-[14px] text-red-600">{error}</p>}
        <p className="text-[13px] text-muted">
          Need a new one?{" "}
          <Link href="/dashboard/invoices/new" className="text-info hover:underline">
            Create it on the Invoices page
          </Link>
          .
        </p>
      </div>
    </Card>
  );
}
