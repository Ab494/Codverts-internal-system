"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { FileText, Plus } from "lucide-react";
import { AcceptQuotationButton } from "@/components/accept-quotation-button";
import { QuotationBuilderModal } from "@/components/quotation-builder-modal";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatDate, formatMoney } from "@/lib/format";
import { fetchQuotations } from "@/lib/sales-api";

/** Quotations for one client. Hidden for roles that cannot read sales. */
export function ClientQuotations({ clientId }: { clientId: number }) {
  const [building, setBuilding] = useState(false);

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["quotations", "client", clientId],
    queryFn: () => fetchQuotations(clientId),
  });

  if (isLoading || isError) return null;
  const rows = data?.results ?? [];

  return (
    <>
      <section className="mt-7 overflow-hidden rounded-2xl border border-blue-100/80 bg-white shadow-[0_4px_18px_rgba(30,64,175,0.07)]">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4 md:px-7">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-cyan-50 text-cyan-600">
              <FileText className="h-5 w-5" />
            </div>
            <h2 className="text-lg font-bold text-slate-900">Quotations</h2>
            <span className="rounded-full bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-700">
              {rows.length}
            </span>
          </div>
          <button
            type="button"
            onClick={() => setBuilding(true)}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-cyan-600 to-blue-700 px-3.5 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors hover:from-cyan-700 hover:to-blue-800"
          >
            <Plus className="h-4 w-4" />
            New quotation
          </button>
        </div>

        {rows.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">No quotations for this client yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[15px]">
              <thead className="border-b border-slate-100 bg-slate-50/70 text-slate-600">
                <tr>
                  <th className="px-5 py-3 font-medium md:px-7">Reference</th>
                  <th className="px-4 py-3 font-medium">Issued</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 text-right font-medium">Total</th>
                  <th className="px-5 py-3 md:px-7" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((q) => (
                  <tr key={q.id} className="align-top hover:bg-slate-50/70">
                    <td className="px-5 py-3 font-semibold text-slate-900 md:px-7">{q.reference}</td>
                    <td className="whitespace-nowrap px-4 py-3 text-slate-600">{formatDate(q.issue_date)}</td>
                    <td className="px-4 py-3">
                      <StatusBadge status={q.status} className="text-[13px]" />
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right tabular-nums text-slate-700">
                      {formatMoney(q.total)}
                    </td>
                    <td className="px-5 py-2 text-right md:px-7">
                      <AcceptQuotationButton quotation={q} clientId={clientId} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {building && (
        <QuotationBuilderModal
          clientId={clientId}
          onClose={() => setBuilding(false)}
          onCreated={() => {
            setBuilding(false);
            refetch();
          }}
        />
      )}
    </>
  );
}
