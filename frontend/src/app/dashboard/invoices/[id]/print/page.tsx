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
const KES = (v: string | number) =>
  `KES ${Number(v || 0).toLocaleString("en-KE", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

const PRINT_CSS = `
@page { size: A4; margin: 12mm; }
@media print {
  body > *:not(#invoice-print-root) { display: none !important; }
  html, body { background: #fff !important; }
}
`;

type Contact = { name: string; title: string } | null;

function InvoiceDocument({ invoice, contact }: { invoice: InvoiceDetail; contact: Contact }) {
  const hasPayments = Number(invoice.amount_paid) > 0;
  const showPaymentDetails = COMPANY.bank || COMPANY.mpesa;

  return (
    <div className="bg-white text-[13px] leading-5 text-ink">
      <header className="flex items-start justify-between gap-6 border-b-2 border-ink pb-4">
        <div>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/logo.jpg" alt={COMPANY.name} className="h-14 w-auto" />
          <p className="mt-2 text-base font-semibold">{COMPANY.name}</p>
          <div className="mt-1 space-y-0.5 text-[12px] text-gray-600">
            {COMPANY.offices.map((o) => (
              <p key={o.label}>
                <span className="font-medium text-gray-800">{o.label}:</span> {o.address}
              </p>
            ))}
            <p>{COMPANY.phones.join(" | ")}</p>
            <p>
              {COMPANY.email} | {COMPANY.website}
            </p>
            {COMPANY.kraPin && <p>KRA PIN: {COMPANY.kraPin}</p>}
          </div>
        </div>
        <div className="text-right">
          <p className="text-2xl font-bold tracking-wide">INVOICE</p>
          <p className="mt-1 font-semibold">{invoice.reference}</p>
          <dl className="mt-2 space-y-0.5 text-[12px]">
            <div className="flex justify-end gap-2">
              <dt className="text-gray-500">Issued</dt>
              <dd className="font-medium">{formatDate(invoice.issue_date)}</dd>
            </div>
            <div className="flex justify-end gap-2">
              <dt className="text-gray-500">Due</dt>
              <dd className="font-medium">{formatDate(invoice.due_date)}</dd>
            </div>
            <div className="flex justify-end gap-2">
              <dt className="text-gray-500">Type</dt>
              <dd className="font-medium">{INVOICE_TYPE_LABELS[invoice.invoice_type] ?? invoice.invoice_type}</dd>
            </div>
            <div className="flex justify-end gap-2">
              <dt className="text-gray-500">Status</dt>
              <dd className="font-medium capitalize">{invoice.status.replace("_", " ")}</dd>
            </div>
          </dl>
        </div>
      </header>

      <section className="mt-5">
        <p className="text-[11px] font-semibold uppercase tracking-wide text-gray-500">Bill to</p>
        <p className="mt-1 text-base font-semibold">{invoice.client_name}</p>
        {contact && (
          <p>
            Attn: {contact.name}
            {contact.title ? `, ${contact.title}` : ""}
          </p>
        )}
        {invoice.client_address && <p className="whitespace-pre-line">{invoice.client_address}</p>}
        {invoice.client_phone && <p>{invoice.client_phone}</p>}
        {invoice.client_email && <p>{invoice.client_email}</p>}
        {invoice.project_name && <p className="text-gray-600">System: {invoice.project_name}</p>}
      </section>

      <table className="mt-5 w-full border-collapse text-left">
        <thead>
          <tr className="border-y border-gray-300 bg-gray-50 text-[12px] text-gray-600">
            <th className="px-2 py-2 font-medium">Description</th>
            <th className="px-2 py-2 text-right font-medium">Qty</th>
            <th className="px-2 py-2 text-right font-medium">Unit price</th>
            <th className="px-2 py-2 text-right font-medium">Amount</th>
          </tr>
        </thead>
        <tbody>
          {invoice.items.map((item, idx) => (
            <tr key={item.id ?? idx} className="break-inside-avoid border-b border-gray-200 align-top">
              <td className="px-2 py-2">
                <p className="font-medium">{item.description}</p>
                {item.module && item.module !== item.description && (
                  <p className="text-[12px] text-gray-500">Module: {item.module}</p>
                )}
              </td>
              <td className="px-2 py-2 text-right">{Number(item.quantity)}</td>
              <td className="px-2 py-2 text-right">{KES(item.unit_price)}</td>
              <td className="px-2 py-2 text-right">{KES(item.line_total ?? 0)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="mt-4 ml-auto w-72 break-inside-avoid space-y-1">
        <div className="flex justify-between">
          <span className="text-gray-600">Subtotal</span>
          <span>{KES(invoice.subtotal)}</span>
        </div>
        {Number(invoice.discount_percent) > 0 && (
          <div className="flex justify-between">
            <span className="text-gray-600">Discount ({Number(invoice.discount_percent)}%)</span>
            <span>- {KES(invoice.discount_amount)}</span>
          </div>
        )}
        {Number(invoice.tax_percent) > 0 && (
          <div className="flex justify-between">
            <span className="text-gray-600">Tax ({Number(invoice.tax_percent)}%)</span>
            <span>{KES(invoice.tax_amount)}</span>
          </div>
        )}
        <div className="flex justify-between border-t-2 border-ink pt-1.5 text-base font-bold">
          <span>Total</span>
          <span>{KES(invoice.total)}</span>
        </div>
        {hasPayments && (
          <>
            <div className="flex justify-between">
              <span className="text-gray-600">Paid</span>
              <span>- {KES(invoice.amount_paid)}</span>
            </div>
            <div className="flex justify-between font-semibold">
              <span>Balance due</span>
              <span>{KES(invoice.balance_due)}</span>
            </div>
          </>
        )}
      </div>

      {invoice.notes && (
        <section className="mt-5 break-inside-avoid">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-gray-500">Notes</p>
          <p className="mt-1 whitespace-pre-line">{invoice.notes}</p>
        </section>
      )}

      {showPaymentDetails && (
        <section className="mt-5 break-inside-avoid rounded border border-gray-300 p-3">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-gray-500">Payment details</p>
          <div className="mt-1 grid gap-x-8 gap-y-2 sm:grid-cols-2 print:grid-cols-2">
            {COMPANY.bank && (
              <div>
                <p className="font-medium">Bank transfer</p>
                <p>{COMPANY.bank.bankName}</p>
                <p>Account name: {COMPANY.bank.accountName}</p>
                <p>Account number: {COMPANY.bank.accountNumber}</p>
                {COMPANY.bank.branch && <p>Branch: {COMPANY.bank.branch}</p>}
              </div>
            )}
            {COMPANY.mpesa && (
              <div>
                <p className="font-medium">M-Pesa</p>
                <p>
                  {COMPANY.mpesa.kind} number: {COMPANY.mpesa.number}
                </p>
                {COMPANY.mpesa.accountName && <p>Account: {COMPANY.mpesa.accountName}</p>}
                <p className="text-gray-600">Quote {invoice.reference} as the reference.</p>
              </div>
            )}
          </div>
        </section>
      )}

      <footer className="mt-8 border-t border-gray-300 pt-3 text-center text-[12px] text-gray-500">
        Thank you for your business. {COMPANY.name} | {COMPANY.email} | {COMPANY.website}
      </footer>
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

      <div className="mx-auto max-w-[210mm] rounded-card border border-line bg-white p-8 shadow-card">
        <InvoiceDocument invoice={invoice} contact={contact} />
      </div>

      {printRoot &&
        createPortal(
          <div className="hidden print:block">
            <InvoiceDocument invoice={invoice} contact={contact} />
          </div>,
          printRoot,
        )}
    </div>
  );
}
