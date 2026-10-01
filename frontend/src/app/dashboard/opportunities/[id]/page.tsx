"use client";

import { useState } from "react";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { fetchOpportunity, fetchQuotations } from "@/lib/sales-api";
import { QuotationBuilderModal } from "@/components/quotation-builder-modal";
import { AcceptQuotationButton } from "@/components/accept-quotation-button";

const STAGE_STYLES: Record<string, string> = {
  qualification: "bg-gray-100 text-gray-700",
  proposal: "bg-blue-100 text-blue-700",
  negotiation: "bg-yellow-100 text-yellow-700",
  won: "bg-green-100 text-green-700",
  lost: "bg-red-100 text-red-700",
};

const QUOTE_STATUS_STYLES: Record<string, string> = {
  draft: "bg-gray-100 text-gray-700",
  sent: "bg-blue-100 text-blue-700",
  accepted: "bg-green-100 text-green-700",
  rejected: "bg-red-100 text-red-700",
  expired: "bg-yellow-100 text-yellow-700",
};

export default function OpportunityDetailPage() {
  const params = useParams();
  const id = Number(params.id);
  const [showBuilder, setShowBuilder] = useState(false);

  const { data: opportunity, isLoading, isError } = useQuery({
    queryKey: ["opportunity", id],
    queryFn: () => fetchOpportunity(id),
    enabled: !Number.isNaN(id),
  });

  const { data: quotations, refetch: refetchQuotations } = useQuery({
    queryKey: ["quotations", id],
    queryFn: () => fetchQuotations(id),
    enabled: !Number.isNaN(id),
  });

  if (isLoading) return <div className="p-8 text-sm text-gray-500">Loading...</div>;
  if (isError || !opportunity)
    return <div className="p-8 text-sm text-red-600">Opportunity not found.</div>;

  return (
    <div className="p-8">
      <h1 className="mb-1 text-xl font-semibold text-gray-900">{opportunity.name}</h1>
      <p className="mb-6 text-sm text-gray-500">{opportunity.client_name}</p>

      <div className="grid max-w-2xl grid-cols-2 gap-4 rounded-lg border border-gray-200 bg-white p-6 text-sm">
        <div>
          <p className="text-gray-500">Stage</p>
          <span
            className={`mt-1 inline-block rounded-full px-2 py-1 text-xs font-medium ${STAGE_STYLES[opportunity.stage]}`}
          >
            {opportunity.stage}
          </span>
        </div>
        <div>
          <p className="text-gray-500">Salesperson</p>
          <p className="font-medium text-gray-900">
            {opportunity.salesperson_name || "Unassigned"}
          </p>
        </div>
        <div>
          <p className="text-gray-500">Estimated Value</p>
          <p className="font-medium text-gray-900">
            {opportunity.estimated_value
              ? `KES ${Number(opportunity.estimated_value).toLocaleString()}`
              : "—"}
          </p>
        </div>
        <div>
          <p className="text-gray-500">Expected Close</p>
          <p className="font-medium text-gray-900">
            {opportunity.expected_close_date || "—"}
          </p>
        </div>
      </div>

      <div className="mb-3 mt-8 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-gray-900">Quotations</h2>
        <button
          onClick={() => setShowBuilder(true)}
          className="rounded-md bg-gray-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-gray-800"
        >
          New Quotation
        </button>
      </div>

      {quotations && quotations.results.length === 0 && (
        <p className="text-sm text-gray-400">No quotations yet.</p>
      )}

      {quotations && quotations.results.length > 0 && (
        <div className="max-w-2xl space-y-2">
          {quotations.results.map((quote) => (
            <div
              key={quote.id}
              className="rounded-md border border-gray-200 bg-white p-4 text-sm"
            >
              <div className="mb-2 flex items-center justify-between">
                <p className="font-medium text-gray-900">{quote.reference}</p>
                <span
                  className={`rounded-full px-2 py-1 text-xs font-medium ${QUOTE_STATUS_STYLES[quote.status]}`}
                >
                  {quote.status}
                </span>
              </div>
              <p className="text-gray-500">Issued {quote.issue_date}</p>
              <div className="mt-2 space-y-1">
                {quote.items.map((item, idx) => (
                  <div key={idx} className="flex justify-between text-gray-600">
                    <span>
                      {item.description} ({item.quantity} x KES{" "}
                      {Number(item.unit_price).toLocaleString()})
                    </span>
                    <span>KES {Number(item.line_total).toLocaleString()}</span>
                  </div>
                ))}
              </div>
              <div className="mt-3 border-t border-gray-100 pt-2 text-right">
                <p className="text-gray-500">
                  Subtotal: KES {Number(quote.subtotal).toLocaleString()}
                </p>
                <p className="text-gray-500">
                  Discount: KES {Number(quote.discount_amount).toLocaleString()}
                </p>
                <p className="text-gray-500">
                  Tax: KES {Number(quote.tax_amount).toLocaleString()}
                </p>
                <p className="font-semibold text-gray-900">
                  Total: KES {Number(quote.total).toLocaleString()}
                </p>
              </div>
              <AcceptQuotationButton quotation={quote} clientId={opportunity.client} />
            </div>
          ))}
        </div>
      )}

      {showBuilder && (
        <QuotationBuilderModal
          opportunityId={id}
          onClose={() => setShowBuilder(false)}
          onCreated={() => {
            setShowBuilder(false);
            refetchQuotations();
          }}
        />
      )}
    </div>
  );
}
