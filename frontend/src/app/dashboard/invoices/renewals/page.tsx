"use client";

import { useState } from "react";
import Link from "next/link";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Play } from "lucide-react";
import { Button, buttonClass } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Select } from "@/components/ui/field";
import { NumberedPagination } from "@/components/ui/numbered-pagination";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { firstError } from "@/lib/errors";
import { fetchRenewalPlans, generateDueRenewals } from "@/lib/finance-api";
import type { RenewalPlanStatus } from "@/lib/finance-api";
import { formatDate, formatMoney } from "@/lib/format";
import { useCan } from "@/lib/use-can";

const STATUS_STYLE: Record<RenewalPlanStatus, string> = {
  active: "bg-green-50 text-green-700",
  paused: "bg-amber-50 text-amber-800",
  ended: "bg-gray-100 text-gray-600",
};

function dayDiff(fromIso: string, toIso: string) {
  return Math.round((Date.parse(`${toIso}T00:00:00Z`) - Date.parse(`${fromIso}T00:00:00Z`)) / 86400000);
}

export default function UpcomingRenewalsPage() {
  const queryClient = useQueryClient();
  const { can } = useCan();
  const { confirm, confirmDialog } = useConfirm();
  const [status, setStatus] = useState("active");
  const [page, setPage] = useState(1);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const pageSize = 20;

  const { data, isLoading, isError } = useQuery({
    queryKey: ["renewal-plans", status, page],
    queryFn: () =>
      fetchRenewalPlans({ status: status || undefined, page, page_size: pageSize, ordering: "next_renewal_date" }),
    placeholderData: keepPreviousData,
  });

  const generate = useMutation({
    mutationFn: generateDueRenewals,
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["renewal-plans"] });
      queryClient.invalidateQueries({ queryKey: ["renewal-plan"] });
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
      setError("");
      setMessage(
        res.generated.length === 0
          ? "Nothing is due yet. No drafts were created."
          : `Created ${res.generated.length} draft renewal invoice(s): ${res.generated.map((g) => g.reference).join(", ")}`,
      );
    },
    onError: (err) => {
      setMessage("");
      setError(firstError(err));
    },
  });

  const rows = data?.results ?? [];
  const today = new Date().toLocaleDateString("en-CA");

  return (
    <div className="p-4 sm:p-6">
      {confirmDialog}
      <section className="overflow-hidden rounded-card border border-line bg-surface shadow-card">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
          <div>
            <h1 className="text-[19px] font-semibold text-ink">Upcoming renewals</h1>
            <p className="text-[14px] text-muted">Yearly plans, soonest renewal first.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link href="/dashboard/invoices" className={buttonClass("secondary")}>
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              Invoices
            </Link>
            {can("finance.edit_invoice") && (
              <Button
                disabled={generate.isPending}
                onClick={() => {
                  confirm({ title: "Generate due renewals?", message: "Creates a draft renewal invoice for every active plan inside its notice window. Nothing is issued automatically.", confirmLabel: "Generate drafts" }, () => generate.mutate());
                }}
              >
                <Play className="h-4 w-4" aria-hidden="true" />
                {generate.isPending ? "Generating..." : "Generate due now"}
              </Button>
            )}
          </div>
        </header>

        <div className="flex items-center gap-3 px-4 py-3">
          <div className="w-44">
            <Select
              aria-label="Filter by status"
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                setPage(1);
              }}
              className="py-1.5"
            >
              <option value="active">Active</option>
              <option value="paused">Paused</option>
              <option value="ended">Ended</option>
              <option value="">All statuses</option>
            </Select>
          </div>
        </div>

        {message && <p className="px-4 pb-3 text-[15px] text-green-700">{message}</p>}
        {error && <p className="px-4 pb-3 text-[15px] text-red-600">{error}</p>}

        {isError ? (
          <p className="px-4 pb-4 text-[15px] text-red-600">Failed to load renewal plans.</p>
        ) : isLoading ? (
          <div className="space-y-2 px-4 pb-4">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-8 w-full" />
            ))}
          </div>
        ) : rows.length === 0 ? (
          <div className="px-4 pb-4">
            <EmptyState
              title="No renewal plans"
              description="Open an issued invoice and use its Renewal tab to set one up."
            />
          </div>
        ) : (
          <div className="overflow-x-auto border-t border-line">
            <table className="w-full text-left text-[15px]">
              <thead className="border-b border-line bg-gray-50 text-gray-600">
                <tr>
                  <th className="whitespace-nowrap px-4 py-3 font-medium">Plan</th>
                  <th className="whitespace-nowrap px-4 py-3 font-medium">Client</th>
                  <th className="whitespace-nowrap px-4 py-3 font-medium">Next renewal</th>
                  <th className="whitespace-nowrap px-4 py-3 font-medium">Timing</th>
                  <th className="whitespace-nowrap px-4 py-3 text-right font-medium">Fee</th>
                  <th className="whitespace-nowrap px-4 py-3 font-medium">Status</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((p) => {
                  const d = dayDiff(today, p.next_renewal_date);
                  const due = p.status === "active" && d <= p.notice_days;
                  const timing = d < 0 ? `${-d} day${d === -1 ? "" : "s"} past` : d === 0 ? "Today" : `In ${d} days`;
                  const href = p.source_invoice ? `/dashboard/invoices/${p.source_invoice}#renewal` : null;
                  return (
                    <tr key={p.id} className="border-b border-line last:border-0 even:bg-gray-50/60 hover:bg-brand-50/40">
                      <td className="px-4 py-2.5 font-medium text-ink">
                        {href ? (
                          <Link href={href} className="hover:underline">
                            {p.name}
                          </Link>
                        ) : (
                          p.name
                        )}
                      </td>
                      <td className="px-4 py-2.5 text-gray-600">{p.client_name}</td>
                      <td className="whitespace-nowrap px-4 py-2.5 text-gray-600">{formatDate(p.next_renewal_date)}</td>
                      <td className="whitespace-nowrap px-4 py-2.5">
                        <span className={due ? "font-medium text-red-700" : "text-gray-600"}>{timing}</span>
                        {due && (
                          <span className="ml-2 rounded-control bg-red-50 px-2 py-0.5 text-[12px] font-medium text-red-700">
                            Draft due
                          </span>
                        )}
                      </td>
                      <td className="whitespace-nowrap px-4 py-2.5 text-right tabular-nums text-ink">
                        {formatMoney(p.annual_amount)}
                      </td>
                      <td className="px-4 py-2.5">
                        <span className={`rounded-control px-2.5 py-0.5 text-[13px] font-medium capitalize ${STATUS_STYLE[p.status]}`}>
                          {p.status}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {data && rows.length > 0 && (
          <div className="border-t border-line px-4 py-3 [&>div]:mt-0">
            <NumberedPagination page={page} pageSize={pageSize} count={data.count} onPageChange={setPage} noun="plans" />
          </div>
        )}
      </section>
    </div>
  );
}
