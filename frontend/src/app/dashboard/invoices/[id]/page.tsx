"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  CalendarDays,
  Clock,
  CreditCard,
  FileText,
  List,
  Mail,
  MapPin,
  Pencil,
  Phone,
  Plus,
  Printer,
  Receipt,
  Send,
  Trash2,
  User,
  Wallet,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Button, buttonClass } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { fetchClient } from "@/lib/clients-api";
import { cn } from "@/lib/cn";
import { firstError } from "@/lib/errors";
import {
  addInvoiceItem,
  cancelInvoice,
  deleteInvoice,
  fetchInvoice,
  issueInvoice,
  recordPayment,
} from "@/lib/finance-api";
import { formatDate } from "@/lib/format";
import { INVOICE_TYPE_LABELS } from "@/lib/invoice-labels";
import { CORE_MODULES } from "@/lib/project-parts-api";
import { useCan } from "@/lib/use-can";
import { RenewalPanel } from "@/components/renewal-panel";
import { InvoiceDocument, type Contact } from "@/components/invoice-document";
import { useConfirm } from "@/components/ui/confirm-dialog";

type Tab = "overview" | "invoice" | "items" | "payments" | "renewal";

function readInvoiceTab(): Tab {
  const hash = window.location.hash.slice(1);
  return hash === "invoice" || hash === "items" || hash === "payments" || hash === "renewal"
    ? hash : "overview";
}

function subscribeToTab(notify: () => void) {
  window.addEventListener("hashchange", notify);
  window.addEventListener("popstate", notify);
  window.addEventListener("codverts:invoice-tab", notify);
  return () => {
    window.removeEventListener("hashchange", notify);
    window.removeEventListener("popstate", notify);
    window.removeEventListener("codverts:invoice-tab", notify);
  };
}

function selectTab(next: Tab) {
  window.history.replaceState(window.history.state, "", `#${next}`);
  // replaceState does not fire hashchange.
  window.dispatchEvent(new Event("codverts:invoice-tab"));
}


/** "KES 16,000", with cents only when there are any. */
const kes = (v: string | number) => {
  const n = Number(v || 0);
  const whole = Number.isInteger(n);
  return `KES ${n.toLocaleString("en-KE", { minimumFractionDigits: whole ? 0 : 2, maximumFractionDigits: 2 })}`;
};

const METHODS: Record<string, string> = {
  mpesa: "M-Pesa",
  bank_transfer: "Bank transfer",
  cash: "Cash",
  card: "Card",
  other: "Other",
};

function dayDiff(fromIso: string, toIso: string) {
  return Math.round((Date.parse(`${toIso}T00:00:00Z`) - Date.parse(`${fromIso}T00:00:00Z`)) / 86400000);
}

function dueNote(status: string, due: string): { text: string; late: boolean } | null {
  if (status === "paid" || status === "cancelled" || status === "draft") return null;
  const d = dayDiff(new Date().toLocaleDateString("en-CA"), due);
  if (d > 1) return { text: `${d} days left`, late: false };
  if (d === 1) return { text: "Due tomorrow", late: false };
  if (d === 0) return { text: "Due today", late: false };
  return { text: `${-d} day${d === -1 ? "" : "s"} overdue`, late: true };
}

function Card({
  icon: Icon,
  title,
  action,
  children,
}: {
  icon: LucideIcon;
  title: string;
  action?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className="overflow-hidden rounded-card border border-line bg-surface shadow-card">
      <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
          <Icon className="h-4 w-4 text-brand-600" aria-hidden="true" />
          {title}
        </h2>
        {action}
      </header>
      {children}
    </section>
  );
}

function Stat({ icon: Icon, label, children }: { icon: LucideIcon; label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-start gap-3 border-l border-line pl-6 first:border-l-0 first:pl-0">
      <Icon className="mt-0.5 h-5 w-5 text-brand-600" aria-hidden="true" />
      <div>
        <dt className="text-xs text-muted">{label}</dt>
        <dd className="text-sm font-semibold text-ink">{children}</dd>
      </div>
    </div>
  );
}

const MENU_ITEM = "flex w-full items-center gap-2 rounded-control px-3 py-2 text-left text-[0.9rem] hover:bg-gray-100";

function MoreMenu({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function onDown(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, []);

  return (
    <div className="relative" ref={ref}>
      <Button variant="secondary" aria-label="More actions" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
        •••
      </Button>
      {open && (
        <div
          className="absolute right-0 z-20 mt-2 w-52 rounded-card border border-line bg-surface p-1 shadow-lg"
          onClick={() => setOpen(false)}
        >
          {children}
        </div>
      )}
    </div>
  );
}

export default function InvoiceDetailPage() {
  const params = useParams();
  const id = Number(params.id);
  const router = useRouter();
  const queryClient = useQueryClient();
  const { can } = useCan();
  const { confirm, confirmDialog } = useConfirm();
  const tab = useSyncExternalStore<Tab>(subscribeToTab, readInvoiceTab, () => "overview");
  const [showPayment, setShowPayment] = useState(false);
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState("mpesa");
  const [reference, setReference] = useState("");
  const [paidOn, setPaidOn] = useState(new Date().toISOString().slice(0, 10));
  const [error, setError] = useState("");
  const [showItem, setShowItem] = useState(false);
  const [itemDesc, setItemDesc] = useState("");
  const [itemModule, setItemModule] = useState("");
  const [itemQty, setItemQty] = useState("1");
  const [itemPrice, setItemPrice] = useState("0");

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

  function refresh() {
    queryClient.invalidateQueries({ queryKey: ["invoice", id] });
    queryClient.invalidateQueries({ queryKey: ["invoices"] });
  }

  const payment = useMutation({
    mutationFn: () => recordPayment({ invoice: id, amount, method, reference, paid_on: paidOn }),
    onSuccess: () => {
      refresh();
      setShowPayment(false);
      setAmount("");
      setReference("");
      setError("");
    },
    onError: (err) => setError(firstError(err)),
  });

  const cancel = useMutation({
    mutationFn: () => cancelInvoice(id),
    onSuccess: () => {
      refresh();
      setError("");
      if (can("finance.create_invoice")) {
        confirm(
          {
            title: "Invoice cancelled",
            message: "It stays on record. Create a corrected invoice, prefilled from this one?",
            confirmLabel: "Create corrected invoice",
            cancelLabel: "Not now",
          },
          () => router.push(`/dashboard/invoices/new?from=${id}`),
        );
      }
    },
    onError: (err) => setError(firstError(err)),
  });

  const issue = useMutation({
    mutationFn: () => issueInvoice(id),
    onSuccess: () => {
      refresh();
      setError("");
    },
    onError: (err) => setError(firstError(err)),
  });

  const remove = useMutation({
    mutationFn: () => deleteInvoice(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
      router.push("/dashboard/invoices");
    },
    onError: (err) => setError(firstError(err)),
  });

  const addItem = useMutation({
    mutationFn: () =>
      addInvoiceItem(id, {
        description: itemDesc.trim(),
        module: itemModule.trim(),
        quantity: itemQty,
        unit_price: itemPrice,
      }),
    onSuccess: () => {
      refresh();
      setShowItem(false);
      setItemDesc("");
      setItemModule("");
      setItemQty("1");
      setItemPrice("0");
      setError("");
    },
    onError: (err) => setError(firstError(err)),
  });

  if (isLoading) {
    return (
      <div className="mx-auto max-w-6xl space-y-4 p-4 sm:p-6">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-40 w-full" />
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }
  if (isError || !invoice) return <div className="p-8 text-sm text-red-600">Invoice not found.</div>;

  const isDraft = invoice.status === "draft";
  const open = invoice.status !== "paid" && invoice.status !== "cancelled";
  const payable = open && !isDraft;
  const canCancel = payable && Number(invoice.amount_paid) === 0 && can("finance.cancel_invoice");
  const canDelete = isDraft && (can("finance.delete_invoice") || can("finance.create_invoice"));
  const canAddItem = isDraft && (can("finance.edit_invoice") || can("finance.create_invoice"));
  const canEdit =
    invoice.status !== "cancelled" &&
    (isDraft ? can("finance.edit_invoice") || can("finance.create_invoice") : can("finance.edit_invoice"));
  const canApprove = isDraft && can("finance.approve_invoice");
  const balance = Number(invoice.balance_due);
  const note = dueNote(invoice.status, invoice.due_date);
  const contacts = clientDetail?.contacts ?? [];
  const primary = contacts.find((c) => c.is_primary) ?? contacts[0];
  const contact: Contact = primary
    ? { name: `${primary.first_name} ${primary.last_name}`.trim(), title: primary.job_title }
    : null;

  const tabs: { key: Tab; label: string }[] = [
    { key: "overview", label: "Overview" },
    { key: "invoice", label: "Invoice" },
    { key: "items", label: `Items (${invoice.items.length})` },
    { key: "payments", label: `Payments (${invoice.payments.length})` },
    { key: "renewal", label: "Renewal" },
  ];

  function openPayment() {
    setAmount(balance.toFixed(2));
    setError("");
    setShowPayment(true);
    selectTab("payments");
    setTimeout(() => document.getElementById("record-payment")?.scrollIntoView({ behavior: "smooth", block: "center" }), 50);
  }

  function submitPayment(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    const value = Number(amount);
    if (!(value > 0)) return setError("Enter an amount greater than zero.");
    if (value > balance + 0.001) return setError("That is more than the balance due.");
    payment.mutate();
  }

  return (
    <div className="mx-auto max-w-6xl space-y-4 p-4 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/dashboard/invoices" className={buttonClass("secondary")}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to invoices
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          <Link href={`/dashboard/invoices/${invoice.id}/print`} className={buttonClass("secondary")}>
            <Printer className="h-4 w-4" aria-hidden="true" />
            Print / Save as PDF
          </Link>
          {canEdit && (
            <Link href={`/dashboard/invoices/${invoice.id}/edit`} className={buttonClass("secondary")}>
              <Pencil className="h-4 w-4" aria-hidden="true" />
              Edit
            </Link>
          )}
          {invoice.status === "cancelled" && can("finance.create_invoice") && (
            <Link href={`/dashboard/invoices/new?from=${invoice.id}`} className={buttonClass("primary")}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Create corrected invoice
            </Link>
          )}
          {(canCancel || canDelete) && (
            <MoreMenu>
              {canCancel && (
                <button
                  type="button"
                  className={cn(MENU_ITEM, "text-red-600")}
                  disabled={cancel.isPending}
                  onClick={() => {
                    confirm({ title: `Cancel ${invoice.reference}?`, message: "It will stay on record as cancelled.", confirmLabel: "Cancel invoice", cancelLabel: "Keep invoice", danger: true }, () => cancel.mutate());
                  }}
                >
                  Cancel invoice
                </button>
              )}
              {canDelete && (
                <button
                  type="button"
                  className={cn(MENU_ITEM, "text-red-600")}
                  disabled={remove.isPending}
                  onClick={() => {
                    confirm({ title: `Delete draft ${invoice.reference}?`, message: "This cannot be undone.", confirmLabel: "Delete draft", danger: true }, () => remove.mutate());
                  }}
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                  Delete draft
                </button>
              )}
            </MoreMenu>
          )}
        </div>
      </div>

      <section className="rounded-card border border-line bg-surface p-4 shadow-card sm:p-5">
        <div className="flex flex-wrap items-center gap-x-8 gap-y-4">
          <div className="flex items-center gap-4">
            <div className="flex h-14 w-14 items-center justify-center rounded-card bg-brand-600 text-white">
              <FileText className="h-7 w-7" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-xl font-semibold leading-tight text-ink">{invoice.reference}</h1>
              <div className="mt-1 flex flex-wrap items-center gap-2 text-[0.9rem] text-gray-600">
                {invoice.client_name}
                <StatusBadge status={invoice.status} className="text-xs" />
                <span className="text-[0.85rem] text-muted">
                  {INVOICE_TYPE_LABELS[invoice.invoice_type] ?? invoice.invoice_type}
                </span>
              </div>
            </div>
          </div>
          <dl className="ml-auto flex flex-wrap items-center gap-x-6 gap-y-3">
            <Stat icon={CalendarDays} label="Issue date">
              {formatDate(invoice.issue_date)}
            </Stat>
            <Stat icon={Clock} label="Due date">
              {formatDate(invoice.due_date)}
              {note && (
                <span
                  className={`ml-2 rounded-control px-2 py-0.5 text-xs font-medium ${
                    note.late ? "bg-red-50 text-red-700" : "bg-brand-50 text-brand-600"
                  }`}
                >
                  {note.text}
                </span>
              )}
            </Stat>
            <Stat icon={Wallet} label="Balance due">
              <span className="text-xl">{kes(invoice.balance_due)}</span>
            </Stat>
          </dl>
        </div>
      </section>

      <div className="flex items-end gap-6 border-b border-line">
      <div role="tablist" className="flex gap-6 overflow-x-auto">
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={tab === t.key}
            onClick={() => selectTab(t.key)}
            className={cn(
              "-mb-px whitespace-nowrap border-b-2 px-1 pb-2.5 pt-1 text-[0.9rem] transition-colors",
              tab === t.key ? "border-danger font-medium text-ink" : "border-transparent text-muted hover:text-ink",
            )}
          >
            {t.label}
          </button>
        ))}
      </div>
      {canApprove && (
        <button
          type="button"
          disabled={issue.isPending}
          onClick={() => {
            confirm({ title: `Issue ${invoice.reference}?`, message: "Its lines can no longer be changed.", confirmLabel: "Issue invoice" }, () => issue.mutate());
          }}
          className="-mb-px flex shrink-0 items-center gap-1.5 whitespace-nowrap border-b-2 border-transparent px-1 pb-2.5 pt-1 text-[0.9rem] font-medium text-brand-600 transition-colors hover:text-ink disabled:opacity-50"
        >
          <Send className="h-4 w-4" aria-hidden="true" />
          {issue.isPending ? "Issuing..." : "Issue invoice"}
        </button>
      )}
      </div>

      {confirmDialog}

      {error && <p className="text-[0.9rem] text-red-600">{error}</p>}

      {tab === "overview" && (
        <div className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-[3fr_2fr] lg:items-start">
            <Card icon={User} title="Client information">
              <div className="grid gap-5 p-4 sm:grid-cols-2">
                <div className="space-y-1.5 text-[0.9rem]">
                  <p className="text-xs text-muted">Company</p>
                  <p className="text-sm font-semibold text-ink">{invoice.client_name}</p>
                  {primary && (
                    <p className="text-gray-600">
                      Attn: {`${primary.first_name} ${primary.last_name}`.trim()}
                      {primary.job_title ? `, ${primary.job_title}` : ""}
                    </p>
                  )}
                  {invoice.client_email && (
                    <p className="flex items-center gap-2 text-gray-700">
                      <Mail className="h-4 w-4 text-gray-400" aria-hidden="true" />
                      {invoice.client_email}
                    </p>
                  )}
                  {invoice.client_phone && (
                    <p className="flex items-center gap-2 text-gray-700">
                      <Phone className="h-4 w-4 text-gray-400" aria-hidden="true" />
                      {invoice.client_phone}
                    </p>
                  )}
                </div>
                <div className="space-y-1.5 border-line text-[0.9rem] sm:border-l sm:pl-5">
                  <p className="flex items-center gap-2 text-xs text-muted">
                    <MapPin className="h-4 w-4 text-gray-400" aria-hidden="true" />
                    Billing address
                  </p>
                  {invoice.client_address ? (
                    <p className="whitespace-pre-line text-gray-700">{invoice.client_address}</p>
                  ) : (
                    <p className="text-gray-400">No address on file</p>
                  )}
                  {invoice.project && invoice.project_name && (
                    <p className="pt-2 text-gray-600">
                      Project:{" "}
                      <Link href={`/dashboard/projects/${invoice.project}`} className="text-info hover:underline">
                        {invoice.project_name}
                      </Link>
                    </p>
                  )}
                </div>
              </div>
            </Card>

            <Card icon={Receipt} title="Invoice summary">
              <dl className="divide-y divide-line text-[0.9rem]">
                <div className="flex justify-between px-4 py-2">
                  <dt className="text-gray-600">Subtotal</dt>
                  <dd className="tabular-nums">{kes(invoice.subtotal)}</dd>
                </div>
                <div className="flex justify-between px-4 py-2">
                  <dt className="text-gray-600">Discount ({Number(invoice.discount_percent)}%)</dt>
                  <dd className="tabular-nums">{kes(invoice.discount_amount)}</dd>
                </div>
                <div className="flex justify-between px-4 py-2">
                  <dt className="text-gray-600">Tax ({Number(invoice.tax_percent)}%)</dt>
                  <dd className="tabular-nums">{kes(invoice.tax_amount)}</dd>
                </div>
                <div className="flex justify-between bg-brand-50 px-4 py-2.5 text-base font-semibold text-ink">
                  <dt>Total</dt>
                  <dd className="tabular-nums">{kes(invoice.total)}</dd>
                </div>
                {Number(invoice.amount_paid) > 0 && (
                  <>
                    <div className="flex justify-between px-4 py-2">
                      <dt className="text-gray-600">Paid</dt>
                      <dd className="tabular-nums">{kes(invoice.amount_paid)}</dd>
                    </div>
                    <div className="flex justify-between px-4 py-2 font-semibold">
                      <dt>Balance due</dt>
                      <dd className="tabular-nums">{kes(invoice.balance_due)}</dd>
                    </div>
                  </>
                )}
              </dl>
            </Card>
          </div>

          {invoice.notes && (
            <Card icon={FileText} title="Notes">
              <p className="whitespace-pre-line px-4 py-3 text-[0.9rem] text-gray-700">{invoice.notes}</p>
            </Card>
          )}
        </div>
      )}

      {tab === "invoice" && (
        <div className="mx-auto w-full max-w-[210mm] overflow-hidden rounded-card border border-line shadow-card">
          <InvoiceDocument invoice={invoice} contact={contact} />
        </div>
      )}

      {tab === "items" && (
        <Card
          icon={List}
          title="Invoice items"
          action={
            canAddItem && !showItem ? (
              <Button size="sm" onClick={() => setShowItem(true)}>
                <Plus className="h-4 w-4" aria-hidden="true" />
                Add item
              </Button>
            ) : undefined
          }
        >
          {showItem && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                setError("");
                addItem.mutate();
              }}
              className="space-y-3 border-b border-line bg-gray-50/60 p-4"
            >
              <datalist id="invoice-item-modules">
                {CORE_MODULES.map((m) => (
                  <option key={m} value={m} />
                ))}
              </datalist>
              <div className="grid gap-3 sm:grid-cols-[1fr_12rem_6rem_9rem]">
                <Field label="Description">
                  <Input required value={itemDesc} onChange={(e) => setItemDesc(e.target.value)} />
                </Field>
                <Field label="Module">
                  <Input
                    list="invoice-item-modules"
                    placeholder="Optional"
                    value={itemModule}
                    onChange={(e) => setItemModule(e.target.value)}
                  />
                </Field>
                <Field label="Qty">
                  <Input
                    type="number"
                    min="0.01"
                    step="0.01"
                    required
                    value={itemQty}
                    onChange={(e) => setItemQty(e.target.value)}
                  />
                </Field>
                <Field label="Unit price (KES)">
                  <Input
                    type="number"
                    min="0"
                    step="0.01"
                    required
                    value={itemPrice}
                    onChange={(e) => setItemPrice(e.target.value)}
                  />
                </Field>
              </div>
              <div className="flex justify-end gap-2">
                <Button variant="secondary" onClick={() => setShowItem(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={addItem.isPending}>
                  {addItem.isPending ? "Adding..." : "Add item"}
                </Button>
              </div>
            </form>
          )}
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[0.9rem]">
              <thead className="border-b border-line bg-gray-50 text-gray-600">
                <tr>
                  <th className="w-12 px-4 py-2.5 font-medium">#</th>
                  <th className="px-4 py-2.5 font-medium">Description</th>
                  <th className="px-4 py-2.5 font-medium">Module</th>
                  <th className="px-4 py-2.5 text-right font-medium">Qty</th>
                  <th className="px-4 py-2.5 text-right font-medium">Unit price</th>
                  <th className="px-4 py-2.5 text-right font-medium">Total</th>
                </tr>
              </thead>
              <tbody>
                {invoice.items.map((item, idx) => (
                  <tr key={item.id ?? idx} className="border-b border-line last:border-0 even:bg-gray-50/60">
                    <td className="px-4 py-2.5 text-gray-500">{idx + 1}</td>
                    <td className="px-4 py-2.5 text-ink">{item.description}</td>
                    <td className="px-4 py-2.5 text-gray-600">{item.module || "-"}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums">{Number(item.quantity)}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-gray-600">{kes(item.unit_price)}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums font-medium text-ink">
                      {kes(item.line_total ?? 0)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {tab === "renewal" && <RenewalPanel invoice={invoice} />}

      {tab === "payments" && (
        <Card
          icon={CreditCard}
          title="Payments"
          action={
            payable && can("finance.record_payment") ? (
              <Button size="sm" onClick={openPayment}>
                <CreditCard className="h-4 w-4" aria-hidden="true" />
                Record payment
              </Button>
            ) : undefined
          }
        >
          <dl className="grid grid-cols-3 divide-x divide-line border-b border-line text-center">
            <div className="px-4 py-3">
              <dt className="text-xs text-muted">Total</dt>
              <dd className="text-base font-semibold tabular-nums text-ink">{kes(invoice.total)}</dd>
            </div>
            <div className="px-4 py-3">
              <dt className="text-xs text-muted">Paid</dt>
              <dd className="text-base font-semibold tabular-nums text-ink">{kes(invoice.amount_paid)}</dd>
            </div>
            <div className="px-4 py-3">
              <dt className="text-xs text-muted">Balance due</dt>
              <dd className="text-base font-semibold tabular-nums text-ink">{kes(invoice.balance_due)}</dd>
            </div>
          </dl>

          {showPayment && (
            <form id="record-payment" onSubmit={submitPayment} className="space-y-3 border-b border-line bg-gray-50/60 p-4">
              <div className="grid gap-3 sm:grid-cols-4">
                <Field label="Amount (KES)">
                  <Input
                    type="number"
                    min="0"
                    step="0.01"
                    required
                    value={amount}
                    onChange={(e) => setAmount(e.target.value)}
                  />
                </Field>
                <Field label="Method">
                  <Select value={method} onChange={(e) => setMethod(e.target.value)}>
                    {Object.entries(METHODS).map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label="Reference">
                  <Input
                    placeholder="e.g. M-Pesa code"
                    value={reference}
                    onChange={(e) => setReference(e.target.value)}
                  />
                </Field>
                <Field label="Paid on">
                  <Input type="date" required value={paidOn} onChange={(e) => setPaidOn(e.target.value)} />
                </Field>
              </div>
              <div className="flex justify-end gap-2">
                <Button variant="secondary" onClick={() => setShowPayment(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={payment.isPending}>
                  {payment.isPending ? "Saving..." : "Save payment"}
                </Button>
              </div>
            </form>
          )}

          {invoice.payments.length === 0 ? (
            <div className="px-4 py-6">
              <p className="font-medium text-ink">No payments recorded yet.</p>
              <p className="text-[0.85rem] text-muted">
                {invoice.status === "cancelled"
                  ? "This invoice was cancelled."
                  : isDraft
                    ? "Issue this invoice to start recording payments."
                    : "This invoice is still unpaid."}
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[0.9rem]">
                <thead className="border-b border-line bg-gray-50 text-gray-600">
                  <tr>
                    <th className="px-4 py-2.5 font-medium">Date</th>
                    <th className="px-4 py-2.5 font-medium">Method</th>
                    <th className="px-4 py-2.5 font-medium">Reference</th>
                    <th className="px-4 py-2.5 text-right font-medium">Amount</th>
                  </tr>
                </thead>
                <tbody>
                  {invoice.payments.map((p) => (
                    <tr key={p.id} className="border-b border-line last:border-0 even:bg-gray-50/60">
                      <td className="px-4 py-2.5 text-gray-600">{formatDate(p.paid_on)}</td>
                      <td className="px-4 py-2.5 text-gray-600">{METHODS[p.method] ?? p.method}</td>
                      <td className="px-4 py-2.5 text-gray-600">{p.reference || "-"}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums font-medium text-ink">{kes(p.amount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}
