"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { InvoiceForm } from "@/components/invoice-form";
import { fetchInvoice } from "@/lib/finance-api";

/** /dashboard/invoices/new?from=<id> starts a new invoice from an existing one, for example a cancelled one. */
function NewInvoice() {
  const from = Number(useSearchParams().get("from"));
  const wanted = Number.isFinite(from) && from > 0;

  const { data: template, isLoading, isError } = useQuery({
    queryKey: ["invoice", from],
    queryFn: () => fetchInvoice(from),
    enabled: wanted,
  });

  if (wanted && isLoading) return <div className="p-8 text-sm text-gray-500">Loading...</div>;
  return <InvoiceForm template={isError ? undefined : template} />;
}

export default function NewInvoicePage() {
  return (
    <Suspense fallback={null}>
      <NewInvoice />
    </Suspense>
  );
}
