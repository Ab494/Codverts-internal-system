"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Printer } from "lucide-react";
import { Button, buttonClass } from "@/components/ui/button";
import { fetchClient } from "@/lib/clients-api";
import { fetchInvoice } from "@/lib/finance-api";
import { InvoiceDocument, type Contact } from "@/components/invoice-document";

// Page margin 0 stops the browser printing its own title, URL and date;
// the document supplies its own margins through padding.
const PRINT_CSS = `
@page { size: A4; margin: 0; }
@media print {
  html, body { margin: 0 !important; background: #fff !important; background-image: none !important; }
  html::before, html::after, body::before, body::after { content: none !important; display: none !important; background: none !important; }
  body > *:not(#invoice-print-root) { display: none !important; }
}
`;

export default function InvoicePrintPage() {
  const params = useParams();
  const id = Number(params.id);
  const [printRoot, setPrintRoot] = useState<HTMLElement | null>(null);

  // The print copy lives directly under <body> so the dashboard shell can be hidden when printing.
  useEffect(() => {
    const el = document.createElement("div");
    el.id = "invoice-print-root";
    document.body.appendChild(el);
    setPrintRoot(el);
    return () => {
      document.body.removeChild(el);
    };
  }, []);

  const { data: invoice, isLoading, isError } = useQuery({
    queryKey: ["invoice", id],
    queryFn: () => fetchInvoice(id),
    enabled: !Number.isNaN(id),
  });

  const { data: clientDetail } = useQuery({
    queryKey: ["client", invoice?.client],
    queryFn: () => fetchClient(invoice!.client),
    enabled: !!invoice,
  });

  if (isLoading) return <div className="p-8 text-sm text-gray-500">Loading...</div>;
  if (isError || !invoice) return <div className="p-8 text-sm text-red-600">Invoice not found.</div>;

  const contacts = clientDetail?.contacts ?? [];
  const primary = contacts.find((c) => c.is_primary) ?? contacts[0];
  const contact: Contact = primary
    ? { name: `${primary.first_name} ${primary.last_name}`.trim(), title: primary.job_title }
    : null;

  return (
    <div className="p-4 sm:p-6">
      <style>{PRINT_CSS}</style>
      <div className="mx-auto mb-4 flex max-w-[210mm] items-center justify-between gap-3">
        <Link href={`/dashboard/invoices/${invoice.id}`} className={buttonClass("secondary")}>
          Back to invoice
        </Link>
        <Button onClick={() => window.print()}>
          <Printer className="h-4 w-4" aria-hidden="true" />
          Print / Save as PDF
        </Button>
      </div>

      <div className="mx-auto max-w-[210mm] border border-line shadow-card">
        <InvoiceDocument invoice={invoice} contact={contact} />
      </div>

      {printRoot &&
        createPortal(
          <div className="hidden w-[210mm] print:block">
            <InvoiceDocument invoice={invoice} contact={contact} />
          </div>,
          printRoot,
        )}
    </div>
  );
}
