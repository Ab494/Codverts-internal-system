"use client";

import { useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { ClientSelect } from "@/components/client-select";
import { Button, buttonClass } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { fetchClient } from "@/lib/clients-api";
import { createInvoice, issueInvoice, updateInvoice } from "@/lib/finance-api";
import { firstError } from "@/lib/errors";
import { formatMoney } from "@/lib/format";
import { CORE_MODULES } from "@/lib/project-parts-api";
import { fetchProjects } from "@/lib/projects-api";
import { useCan } from "@/lib/use-can";
import type { InvoiceDetail, InvoiceItem, InvoiceType } from "@/lib/types";

const TYPE_OPTIONS: { value: InvoiceType; label: string }[] = [
  { value: "new_system", label: "New project" },
  { value: "upgrade", label: "Upgrade" },
  { value: "server_renewal", label: "Server renewal" },
  { value: "other", label: "Other" },
];

const GRID = "sm:grid-cols-[1fr_11rem_5rem_8rem_7rem_2.5rem]";

const emptyItem = (): InvoiceItem => ({
  description: "",
  module: "",
  quantity: "1",
  unit_price: "0",
  sort_order: 0,
});

const round2 = (n: number) => Math.round(n * 100) / 100;
const lineTotal = (i: InvoiceItem) => (Number(i.quantity) || 0) * (Number(i.unit_price) || 0);

/** Add days to a YYYY-MM-DD string using UTC, so the local timezone cannot shift the date. */
function addDays(from: string, days: number) {
  const d = new Date(`${from}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** New invoice (no prop) or edit an existing one. An issued invoice only allows due date, notes and system. */
export function InvoiceForm({ invoice, template }: { invoice?: InvoiceDetail; template?: InvoiceDetail }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { can } = useCan();
  const today = new Date().toISOString().slice(0, 10);
  const locked = !!invoice && invoice.status !== "draft";
  // A template pre-fills a new invoice (for example from a cancelled one); an invoice is being edited.
  const source = invoice ?? template;

  const [client, setClient] = useState(source ? String(source.client) : "");
  const [invoiceType, setInvoiceType] = useState<InvoiceType>(source?.invoice_type ?? "new_system");
  const [projectId, setProjectId] = useState(source?.project ? String(source.project) : "");
  const [issueDate, setIssueDate] = useState(invoice?.issue_date ?? today);
  const [dueDate, setDueDate] = useState(invoice?.due_date ?? "");
  const [taxPercent, setTaxPercent] = useState(source ? String(Number(source.tax_percent)) : "0");
  const [discountPercent, setDiscountPercent] = useState(source ? String(Number(source.discount_percent)) : "0");
  const [notes, setNotes] = useState(source?.notes ?? "");
  const [items, setItems] = useState<InvoiceItem[]>(
    source
      ? source.items.map((i, idx) => ({
          id: i.id,
          description: i.description,
          module: i.module ?? "",
          quantity: i.quantity,
          unit_price: i.unit_price,
          sort_order: idx,
        }))
      : [emptyItem()],
  );
  const [error, setError] = useState("");
  const intent = useRef<"draft" | "issue">("draft");

  const { data: clientDetail } = useQuery({
    queryKey: ["client", client],
    queryFn: () => fetchClient(Number(client)),
    enabled: !!client,
  });

  const { data: projectData, isError: projectsError } = useQuery({
    queryKey: ["projects", "for-invoice"],
    queryFn: () => fetchProjects(),
  });

  const allProjects = projectData?.results ?? [];
  const clientNum = client ? Number(client) : null;
  const systemOptions = allProjects.filter((p) => !clientNum || p.client == null || p.client === clientNum);
  const selectedMissing =
    !!projectId && !systemOptions.some((p) => String(p.id) === projectId) && invoice?.project === Number(projectId);

  function handleClient(next: string) {
    setClient(next);
    const chosen = allProjects.find((p) => String(p.id) === projectId);
    if (chosen && chosen.client != null && String(chosen.client) !== next) setProjectId("");
  }

  // Same arithmetic as the Invoice model, so the preview matches what is saved.
  const totals = useMemo(() => {
    const subtotal = items.reduce((sum, i) => sum + lineTotal(i), 0);
    const discount = round2((subtotal * (Number(discountPercent) || 0)) / 100);
    const tax = round2(((subtotal - discount) * (Number(taxPercent) || 0)) / 100);
    return { subtotal, discount, tax, total: subtotal - discount + tax };
  }, [items, taxPercent, discountPercent]);

  const save = useMutation({
    mutationFn: async (issue: boolean) => {
      const project = projectId ? Number(projectId) : null;
      if (invoice && locked) {
        return updateInvoice(invoice.id, { due_date: dueDate, notes, project });
      }
      const payload = {
        client: Number(client),
        invoice_type: invoiceType,
        issue_date: issueDate,
        due_date: dueDate,
        tax_percent: taxPercent || "0",
        discount_percent: discountPercent || "0",
        notes,
        project,
        items: items.map((item, idx) => ({
          description: item.description,
          module: item.module ?? "",
          quantity: item.quantity,
          unit_price: item.unit_price,
          sort_order: idx,
        })),
      };
      if (!invoice) return createInvoice({ ...payload, issue });
      const saved = await updateInvoice(invoice.id, payload);
      return issue ? issueInvoice(invoice.id) : saved;
    },
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
      queryClient.invalidateQueries({ queryKey: ["invoice", saved.id] });
      router.push(`/dashboard/invoices/${saved.id}`);
    },
    onError: (err) => setError(firstError(err)),
  });

  function updateItem(index: number, field: keyof InvoiceItem, value: string) {
    setItems((prev) => prev.map((item, i) => (i === index ? { ...item, [field]: value } : item)));
  }

  function addCoreModules() {
    setItems((prev) => {
      // Drop the untouched starter row so the list does not begin with an empty line.
      const base = prev.length === 1 && !prev[0].description && Number(prev[0].unit_price) === 0 ? [] : prev;
      const added = CORE_MODULES.filter((m) => !base.some((i) => i.module === m)).map(
        (m): InvoiceItem => ({ description: m, module: m, quantity: "1", unit_price: "0", sort_order: 0 }),
      );
      return [...base, ...added];
    });
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    const issue = intent.current === "issue";
    if (!locked && !client) return setError("Select a client.");
    if (dueDate < issueDate) return setError("The due date cannot be before the issue date.");
    if (issue && totals.total <= 0) return setError("Add at least one line with an amount before issuing.");
    save.mutate(issue);
  }

  const title = invoice ? `Edit ${invoice.reference}` : "New invoice";
  const backHref = invoice ? `/dashboard/invoices/${invoice.id}` : "/dashboard/invoices";
  const canIssue = can("finance.approve_invoice");

  return (
    <div className="p-4 sm:p-6">
      <section className="mx-auto max-w-4xl overflow-hidden rounded-card border border-line bg-surface shadow-card">
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <div>
            <h1 className="text-lg font-semibold text-ink">{title}</h1>
            {locked && (
              <p className="text-[0.85rem] text-muted">
                This invoice has been issued. Only the due date, notes and system can be changed.
              </p>
            )}
            {template && !invoice && (
              <p className="text-[0.85rem] text-muted">
                Prefilled from {template.reference}. Check the details, set the dates, then save.
              </p>
            )}
          </div>
          <Link href={backHref} className={buttonClass("secondary")}>
            Back
          </Link>
        </header>

        <form onSubmit={handleSubmit} className="space-y-5 p-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Client">
              {locked ? (
                <Input disabled value={invoice?.client_name ?? ""} readOnly />
              ) : (
                <ClientSelect value={client} onChange={handleClient} />
              )}
            </Field>
            <Field label="Invoice type">
              <Select
                disabled={locked}
                value={invoiceType}
                onChange={(e) => setInvoiceType(e.target.value as InvoiceType)}
              >
                {TYPE_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </Select>
            </Field>
          </div>

          {clientDetail && (
            <dl className="grid gap-x-6 gap-y-1 rounded-card border border-line bg-gray-50 p-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-xs text-muted">Company</dt>
                <dd className="text-ink">{clientDetail.name}</dd>
              </div>
              <div>
                <dt className="text-xs text-muted">Email</dt>
                <dd className="text-ink">{clientDetail.email || "-"}</dd>
              </div>
              <div>
                <dt className="text-xs text-muted">Phone</dt>
                <dd className="text-ink">{clientDetail.phone || "-"}</dd>
              </div>
              <div>
                <dt className="text-xs text-muted">Address</dt>
                <dd className="text-ink">{clientDetail.address || "-"}</dd>
              </div>
            </dl>
          )}

          {!projectsError && (
            <Field label="Project (optional)">
              <Select value={projectId} onChange={(e) => setProjectId(e.target.value)}>
                <option value="">Not linked to a project</option>
                {selectedMissing && invoice && <option value={projectId}>{invoice.project_name}</option>}
                {systemOptions.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                    {p.client_name ? ` · ${p.client_name}` : ""}
                  </option>
                ))}
              </Select>
            </Field>
          )}

          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Issue date">
              <Input
                type="date"
                required
                disabled={locked}
                value={issueDate}
                onChange={(e) => setIssueDate(e.target.value)}
              />
            </Field>
            <div>
              <Field label="Due date">
                <Input type="date" required value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
              </Field>
              <div className="mt-1.5 flex gap-2">
                <Button variant="secondary" size="sm" onClick={() => setDueDate(addDays(issueDate, 14))}>
                  14 days
                </Button>
                <Button variant="secondary" size="sm" onClick={() => setDueDate(addDays(issueDate, 30))}>
                  30 days
                </Button>
              </div>
            </div>
          </div>

          <div>
            <div className="mb-2 flex items-center justify-between gap-2">
              <h2 className="text-sm font-medium text-gray-700">Line items</h2>
              {!locked && (
                <div className="flex gap-2">
                  {invoiceType === "new_system" && (
                    <Button variant="secondary" size="sm" onClick={addCoreModules}>
                      Add core modules
                    </Button>
                  )}
                  <Button variant="secondary" size="sm" onClick={() => setItems((p) => [...p, emptyItem()])}>
                    <Plus className="h-4 w-4" aria-hidden="true" />
                    Add item
                  </Button>
                </div>
              )}
            </div>
            <datalist id="core-modules">
              {CORE_MODULES.map((m) => (
                <option key={m} value={m} />
              ))}
            </datalist>
            <div className={`mb-1 hidden gap-2 px-1 text-xs font-medium text-muted sm:grid ${GRID}`}>
              <span>Description</span>
              <span>Module</span>
              <span>Qty</span>
              <span>Unit price</span>
              <span className="text-right">Line total</span>
              <span />
            </div>
            <div className="space-y-2">
              {items.map((item, idx) => (
                <div key={item.id ?? idx} className={`grid items-center gap-2 ${GRID}`}>
                  <Input
                    placeholder="Description"
                    required
                    disabled={locked}
                    value={item.description}
                    onChange={(e) => updateItem(idx, "description", e.target.value)}
                  />
                  <Input
                    list="core-modules"
                    placeholder="Module (optional)"
                    aria-label="Module"
                    disabled={locked}
                    value={item.module ?? ""}
                    onChange={(e) => updateItem(idx, "module", e.target.value)}
                  />
                  <Input
                    type="number"
                    min="0"
                    step="0.01"
                    required
                    aria-label="Quantity"
                    disabled={locked}
                    value={item.quantity}
                    onChange={(e) => updateItem(idx, "quantity", e.target.value)}
                  />
                  <Input
                    type="number"
                    min="0"
                    step="0.01"
                    required
                    aria-label="Unit price"
                    disabled={locked}
                    value={item.unit_price}
                    onChange={(e) => updateItem(idx, "unit_price", e.target.value)}
                  />
                  <p className="text-right text-sm text-gray-700">{formatMoney(lineTotal(item))}</p>
                  {!locked && items.length > 1 ? (
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label="Remove item"
                      onClick={() => setItems((p) => p.filter((_, i) => i !== idx))}
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                    </Button>
                  ) : (
                    <span />
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="grid gap-5 sm:grid-cols-2">
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <Field label="Discount %">
                  <Input
                    type="number"
                    min="0"
                    max="100"
                    step="0.01"
                    disabled={locked}
                    value={discountPercent}
                    onChange={(e) => setDiscountPercent(e.target.value)}
                  />
                </Field>
                <Field label="Tax %">
                  <Input
                    type="number"
                    min="0"
                    max="100"
                    step="0.01"
                    disabled={locked}
                    value={taxPercent}
                    onChange={(e) => setTaxPercent(e.target.value)}
                  />
                </Field>
              </div>
              <Field label="Notes">
                <Textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} />
              </Field>
            </div>

            <dl className="space-y-1 self-start rounded-card border border-line bg-gray-50 p-4 text-sm">
              <div className="flex justify-between">
                <dt className="text-gray-600">Subtotal</dt>
                <dd className="text-gray-900">{formatMoney(totals.subtotal)}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-600">Discount</dt>
                <dd className="text-gray-900">- {formatMoney(totals.discount)}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-600">Tax</dt>
                <dd className="text-gray-900">{formatMoney(totals.tax)}</dd>
              </div>
              <div className="flex justify-between border-t border-line pt-2 text-base font-semibold">
                <dt className="text-ink">Total</dt>
                <dd className="text-ink">{formatMoney(totals.total)}</dd>
              </div>
            </dl>
          </div>

          {error && <p className="text-sm text-red-600">{error}</p>}

          <div className="flex flex-wrap justify-end gap-2 border-t border-line pt-4">
            <Link href={backHref} className={buttonClass("secondary")}>
              Cancel
            </Link>
            {locked ? (
              <Button type="submit" disabled={save.isPending} onClick={() => (intent.current = "draft")}>
                {save.isPending ? "Saving..." : "Save changes"}
              </Button>
            ) : (
              <>
                <Button
                  type="submit"
                  variant={canIssue ? "secondary" : "primary"}
                  disabled={save.isPending}
                  onClick={() => (intent.current = "draft")}
                >
                  {save.isPending && intent.current === "draft" ? "Saving..." : invoice ? "Save draft" : "Save as draft"}
                </Button>
                {canIssue && (
                  <Button type="submit" disabled={save.isPending} onClick={() => (intent.current = "issue")}>
                    {save.isPending && intent.current === "issue"
                      ? "Issuing..."
                      : invoice
                        ? "Save and issue"
                        : "Create and issue"}
                  </Button>
                )}
              </>
            )}
          </div>
        </form>
      </section>
    </div>
  );
}
