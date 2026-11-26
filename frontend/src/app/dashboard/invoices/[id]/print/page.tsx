"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Printer } from "lucide-react";
import { Button, buttonClass } from "@/components/ui/button";
import { fetchClient } from "@/lib/clients-api";
import { COMPANY } from "@/lib/company";
import { fetchInvoice } from "@/lib/finance-api";
import { formatDate } from "@/lib/format";
import { INVOICE_TYPE_LABELS } from "@/lib/invoice-labels";
import type { InvoiceDetail } from "@/lib/types";

/** Two decimals on purpose: this is a legal document, so no rounding to whole shillings. */
const num = (v: string | number) =>
  Number(v || 0).toLocaleString("en-KE", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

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

type Contact = { name: string; title: string } | null;

function InvoiceDocument({ invoice, contact }: { invoice: InvoiceDetail; contact: Contact }) {
  const hasPayments = Number(invoice.amount_paid) > 0;
  const showPaymentDetails = COMPANY.bank || COMPANY.mpesa;

  return (
    <div className="box-border flex min-h-[295mm] flex-col bg-white p-[12mm] text-[13.5px] leading-[22px] text-ink tabular-nums [-webkit-print-color-adjust:exact] [print-color-adjust:exact] [-webkit-box-decoration-break:clone] [box-decoration-break:clone]">
      <header className="flex items-start justify-between gap-8 border-b-2 border-ink pb-4">
        <div>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/logo.jpg" alt={COMPANY.name} className="h-12 w-auto" />
          <p className="mt-2 text-[17px] font-bold">{COMPANY.name}</p>
          <div className="mt-0.5 text-[12.5px] leading-5 text-gray-700">
            {COMPANY.offices.map((o) => (
              <p key={o.label}>
                <span className="font-semibold text-ink">{o.label}:</span> {o.address}
              </p>
            ))}
            <p>{COMPANY.phones.join(" / ")}</p>
            <p>
              {COMPANY.email} &middot; {COMPANY.website}
            </p>
            {COMPANY.kraPin && <p>KRA PIN: {COMPANY.kraPin}</p>}
          </div>
        </div>

        <div className="shrink-0 text-right">
          <p className="text-[30px] font-bold leading-none">Invoice</p>
          <p className="mt-2 text-[15px] font-semibold">{invoice.reference}</p>
          <dl className="mt-3 grid grid-cols-[auto_auto] justify-end gap-x-5 gap-y-0.5 text-[13px]">
            <dt className="text-gray-600">Date</dt>
            <dd className="text-right font-medium">{formatDate(invoice.issue_date)}</dd>
            <dt className="text-gray-600">Due</dt>
            <dd className="text-right font-medium">{formatDate(invoice.due_date)}</dd>
            <dt className="text-gray-600">Type</dt>
            <dd className="text-right font-medium">
              {INVOICE_TYPE_LABELS[invoice.invoice_type] ?? invoice.invoice_type}
            </dd>
            {invoice.period_start && invoice.period_end && (
              <>
                <dt className="text-gray-600">Service period</dt>
                <dd className="text-right font-medium">
                  {formatDate(invoice.period_start)} to {formatDate(invoice.period_end)}
                </dd>
              </>
            )}
            {invoice.project_name && (
              <>
                <dt className="text-gray-600">Project</dt>
                <dd className="text-right font-medium">{invoice.project_name}</dd>
              </>
            )}
          </dl>
        </div>
      </header>

      <section className="mt-5">
        <p className="text-[13px] font-semibold text-gray-600">Bill to</p>
        <p className="mt-0.5 text-[16px] font-bold">{invoice.client_name}</p>
        {contact && (
          <p>
            Attn: {contact.name}
            {contact.title ? `, ${contact.title}` : ""}
          </p>
        )}
        {invoice.client_address && <p className="whitespace-pre-line">{invoice.client_address}</p>}
        {invoice.client_phone && <p>{invoice.client_phone}</p>}
        {invoice.client_email && <p>{invoice.client_email}</p>}
      </section>

      <table className="mt-5 w-full border-collapse text-left">
        <thead>
          <tr className="bg-gray-100 text-[12.5px] font-semibold text-gray-700">
            <th className="px-3 py-2">Description</th>
            <th className="w-16 px-3 py-2 text-right">Qty</th>
            <th className="w-36 px-3 py-2 text-right">Unit price (KES)</th>
            <th className="w-36 px-3 py-2 text-right">Amount (KES)</th>
          </tr>
        </thead>
        <tbody>
          {invoice.items.map((item, idx) => (
            <tr key={item.id ?? idx} className="break-inside-avoid border-b border-gray-200 align-top">
              <td className="px-3 py-1.5">
                <p className="font-medium">{item.description}</p>
                {item.module && item.module !== item.description && (
                  <p className="text-[12.5px] text-gray-600">{item.module}</p>
                )}
              </td>
              <td className="px-3 py-1.5 text-right">{Number(item.quantity)}</td>
              <td className="px-3 py-1.5 text-right">{num(item.unit_price)}</td>
              <td className="px-3 py-1.5 text-right">{num(item.line_total ?? 0)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="ml-auto mt-4 w-80 break-inside-avoid">
        <div className="flex justify-between px-3 py-0.5">
          <span className="text-gray-700">Subtotal</span>
          <span>{num(invoice.subtotal)}</span>
        </div>
        {Number(invoice.discount_percent) > 0 && (
          <div className="flex justify-between px-3 py-0.5">
            <span className="text-gray-700">Discount ({Number(invoice.discount_percent)}%)</span>
            <span>-{num(invoice.discount_amount)}</span>
          </div>
        )}
        {Number(invoice.tax_percent) > 0 && (
          <div className="flex justify-between px-3 py-0.5">
            <span className="text-gray-700">Tax ({Number(invoice.tax_percent)}%)</span>
            <span>{num(invoice.tax_amount)}</span>
          </div>
        )}
        <div className="mt-1.5 flex justify-between bg-gray-100 px-3 py-2 text-[16px] font-bold">
          <span>Total</span>
          <span>KES {num(invoice.total)}</span>
        </div>
        {hasPayments && (
          <>
            <div className="flex justify-between px-3 pt-1.5">
              <span className="text-gray-700">Paid</span>
              <span>-{num(invoice.amount_paid)}</span>
            </div>
            <div className="flex justify-between px-3 py-0.5 font-bold">
              <span>Balance due</span>
              <span>KES {num(invoice.balance_due)}</span>
            </div>
          </>
        )}
      </div>

      {invoice.notes && (
        <section className="mt-6 break-inside-avoid">
          <p className="text-[13px] font-semibold text-gray-600">Notes</p>
          <p className="whitespace-pre-line">{invoice.notes}</p>
        </section>
      )}

      <div className="mt-auto pt-6">
        <section className="break-inside-avoid border-t-2 border-ink pt-4 text-[12.5px] leading-5">
          <p className="text-gray-700">
            Payment is due by <span className="font-semibold text-ink">{formatDate(invoice.due_date)}</span>. Please
            quote {invoice.reference} when paying.
          </p>
          {showPaymentDetails && (
            <div className="mt-3 grid grid-cols-2 gap-8">
              {COMPANY.bank && (
                <div>
                  <p className="font-semibold">Bank transfer</p>
                  <p>{COMPANY.bank.bankName}{COMPANY.bank.branch ? `, ${COMPANY.bank.branch}` : ""}</p>
                  <p>Account name: {COMPANY.bank.accountName}</p>
                  <p>Account number: {COMPANY.bank.accountNumber}</p>
                  
                </div>
              )}
              {COMPANY.mpesa && (
                <div>
                  <p className="font-semibold">M-Pesa</p>
                  <p>
                    {COMPANY.mpesa.kind} number: {COMPANY.mpesa.number}
                  </p>
                  {COMPANY.mpesa.accountName && <p>Account: {COMPANY.mpesa.accountName}</p>}
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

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
