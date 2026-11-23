"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { InvoiceForm } from "@/components/invoice-form";
import { buttonClass } from "@/components/ui/button";
import { fetchInvoice } from "@/lib/finance-api";

export default function EditInvoicePage() {
  const params = useParams();
  const id = Number(params.id);

  const { data: invoice, isLoading, isError } = useQuery({
    queryKey: ["invoice", id],
    queryFn: () => fetchInvoice(id),
    enabled: !Number.isNaN(id),
  });

  if (isLoading) return <div className="p-8 text-sm text-gray-500">Loading...</div>;
  if (isError || !invoice) return <div className="p-8 text-sm text-red-600">Invoice not found.</div>;

  if (invoice.status === "cancelled") {
    return (
      <div className="space-y-3 p-8 text-sm text-gray-700">
        <p>{invoice.reference} was cancelled and can no longer be edited.</p>
        <Link href={`/dashboard/invoices/${invoice.id}`} className={buttonClass("secondary")}>
          Back to the invoice
        </Link>
      </div>
    );
  }

  return <InvoiceForm invoice={invoice} />;
}
