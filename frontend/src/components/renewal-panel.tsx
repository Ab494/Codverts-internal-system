"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Play, Repeat } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/field";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { firstError } from "@/lib/errors";
import {
  createRenewalPlan,
  deleteRenewalPlan,
  fetchRenewalPlan,
  generateRenewal,
  updateRenewalPlan,
} from "@/lib/finance-api";
import type { InvoiceRenewalFields, RenewalPlanPayload, RenewalPlanStatus } from "@/lib/finance-api";
import { formatDate } from "@/lib/format";
import type { InvoiceDetail } from "@/lib/types";
import { useCan } from "@/lib/use-can";

type InvoiceWithRenewal = InvoiceDetail & InvoiceRenewalFields;

const kes = (v: string | number) => {
  const n = Number(v || 0);
  const whole = Number.isInteger(n);
  return `KES ${n.toLocaleString("en-KE", { minimumFractionDigits: whole ? 0 : 2, maximumFractionDigits: 2 })}`;
};

/** The same day next year (29 Feb becomes 28 Feb), matching the backend. */
function addYearIso(iso: string) {
  const [y, m, d] = iso.split("-").map(Number);
  const dt = new Date(Date.UTC(y + 1, m - 1, d));
  if (dt.getUTCMonth() !== m - 1) dt.setUTCDate(0);
  return dt.toISOString().slice(0, 10);
}

const STATUS_STYLE: Record<RenewalPlanStatus, string> = {
  active: "bg-green-50 text-green-700",
  paused: "bg-amber-50 text-amber-800",
  ended: "bg-gray-100 text-gray-600",
};

interface FormState {
  name: string;
  annual_amount: string;
  increase_percent: string;
  tax_percent: string;
  covered_modules: string;
  next_renewal_date: string;
  notice_days: string;
}

function initialFromInvoice(inv: InvoiceWithRenewal): FormState {
  const modules = Array.from(new Set(inv.items.map((i) => (i.module || "").trim()).filter(Boolean)));
  return {
    name: `${inv.project_name || inv.client_name} annual renewal`,
    annual_amount: "",
    increase_percent: "0",
    tax_percent: String(Number(inv.tax_percent || 0)),
    covered_modules: modules.join(", "),
    next_renewal_date: addYearIso(inv.period_start || inv.issue_date),
    notice_days: "30",
  };
}

function toPayload(f: FormState): RenewalPlanPayload {
  return {
    name: f.name.trim() || undefined,
    annual_amount: f.annual_amount,
    increase_percent: f.increase_percent || "0",
    tax_percent: f.tax_percent || "0",
    covered_modules: f.covered_modules.trim(),
    next_renewal_date: f.next_renewal_date,
    notice_days: Number(f.notice_days || 30),
  };
}

function PlanFields({ form, onChange }: { form: FormState; onChange: (next: FormState) => void }) {
  const set = (key: keyof FormState) => (e: React.ChangeEvent<HTMLInputElement>) =>
    onChange({ ...form, [key]: e.target.value });
  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Plan name">
          <Input value={form.name} onChange={set("name")} />
        </Field>
        <Field label="Yearly fee (KES, before tax)">
          <Input type="number" min="0.01" step="0.01" required value={form.annual_amount} onChange={set("annual_amount")} />
        </Field>
      </div>
      <div className="grid gap-3 sm:grid-cols-4">
        <Field label="Next renewal date">
          <Input type="date" required value={form.next_renewal_date} onChange={set("next_renewal_date")} />
        </Field>
        <Field label="Yearly increase (%)">
          <Input type="number" min="0" max="100" step="0.01" value={form.increase_percent} onChange={set("increase_percent")} />
        </Field>
        <Field label="Tax (%)">
          <Input type="number" min="0" max="100" step="0.01" value={form.tax_percent} onChange={set("tax_percent")} />
        </Field>
        <Field label="Draft days before">
          <Input type="number" min="0" max="120" step="1" value={form.notice_days} onChange={set("notice_days")} />
        </Field>
      </div>
      <Field label="Covered modules">
        <Input placeholder="e.g. POS, Reports, Inventory" value={form.covered_modules} onChange={set("covered_modules")} />
      </Field>
    </div>
  );
}

function Shell({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="overflow-hidden rounded-card border border-line bg-surface shadow-card">
      <header className="flex items-center gap-2 border-b border-line px-4 py-3">
        <Repeat className="h-4 w-4 text-brand-600" aria-hidden="true" />
        <h2 className="text-[16px] font-semibold text-ink">{title}</h2>
      </header>
      {children}
    </section>
  );
}

function SetupForm({ invoice }: { invoice: InvoiceWithRenewal }) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState<FormState>(() => initialFromInvoice(invoice));
  const [error, setError] = useState("");

  const create = useMutation({
    mutationFn: () => createRenewalPlan({ source_invoice: invoice.id, ...toPayload(form) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["invoice", invoice.id] });
      queryClient.invalidateQueries({ queryKey: ["renewal-plans"] });
      setError("");
    },
    onError: (err) => setError(firstError(err)),
  });

  return (
    <Shell title="Set up yearly renewal">
      <form
        className="space-y-3 p-4"
        onSubmit={(e) => {
          e.preventDefault();
          setError("");
          if (!(Number(form.annual_amount) > 0)) return setError("Enter the yearly fee.");
          create.mutate();
        }}
      >
        <p className="text-[14px] text-muted">
          One flat yearly fee for the whole system. A draft renewal invoice is created from this plan each year, and
          nothing is issued automatically.
        </p>
        <PlanFields form={form} onChange={setForm} />
        {error && <p className="text-[15px] text-red-600">{error}</p>}
        <div className="flex justify-end">
          <Button type="submit" disabled={create.isPending}>
            {create.isPending ? "Saving..." : "Create renewal plan"}
          </Button>
        </div>
      </form>
    </Shell>
  );
}

function PlanView({ planId, currentInvoiceId, canEdit }: { planId: number; currentInvoiceId: number; canEdit: boolean }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { can } = useCan();
  const { confirm, confirmDialog } = useConfirm();
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<FormState | null>(null);
  const [error, setError] = useState("");

  const { data: plan, isLoading, isError } = useQuery({
    queryKey: ["renewal-plan", planId],
    queryFn: () => fetchRenewalPlan(planId),
  });

  function refresh() {
    queryClient.invalidateQueries({ queryKey: ["renewal-plan", planId] });
    queryClient.invalidateQueries({ queryKey: ["renewal-plans"] });
    queryClient.invalidateQueries({ queryKey: ["invoice"] });
    queryClient.invalidateQueries({ queryKey: ["invoices"] });
  }

  const update = useMutation({
    mutationFn: (payload: Partial<RenewalPlanPayload>) => updateRenewalPlan(planId, payload),
    onSuccess: () => {
      refresh();
      setEditing(false);
      setError("");
    },
    onError: (err) => setError(firstError(err)),
  });

  const generate = useMutation({
    mutationFn: () => generateRenewal(planId),
    onSuccess: (inv) => {
      refresh();
      router.push(`/dashboard/invoices/${inv.id}`);
    },
    onError: (err) => setError(firstError(err)),
  });

  const remove = useMutation({
    mutationFn: () => deleteRenewalPlan(planId),
    onSuccess: () => {
      refresh();
      router.push("/dashboard/invoices");
    },
    onError: (err) => setError(firstError(err)),
  });

  if (isLoading) return <Skeleton className="h-48 w-full" />;
  if (isError || !plan) return <p className="text-[15px] text-red-600">Could not load the renewal plan.</p>;

  function startEdit() {
    if (!plan) return;
    setForm({
      name: plan.name,
      annual_amount: plan.annual_amount,
      increase_percent: String(Number(plan.increase_percent)),
      tax_percent: String(Number(plan.tax_percent)),
      covered_modules: plan.covered_modules,
      next_renewal_date: plan.next_renewal_date,
      notice_days: String(plan.notice_days),
    });
    setError("");
    setEditing(true);
  }

  const busy = update.isPending || generate.isPending || remove.isPending;

  return (
    <div className="space-y-4">
      {confirmDialog}
      <Shell title={plan.name}>
        <div className="space-y-4 p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className={`rounded-control px-2.5 py-0.5 text-[13px] font-medium capitalize ${STATUS_STYLE[plan.status]}`}>
              {plan.status}
            </span>
            {canEdit && !editing && (
              <div className="flex flex-wrap gap-2">
                {plan.status === "active" && (
                  <Button
                    size="sm"
                    disabled={busy}
                    onClick={() => {
                      confirm({ title: "Generate renewal now?", message: `Creates a draft renewal invoice for ${formatDate(plan.next_renewal_date)}. Nothing is issued until you issue it.`, confirmLabel: "Generate draft" }, () => generate.mutate());
                    }}
                  >
                    <Play className="h-4 w-4" aria-hidden="true" />
                    {generate.isPending ? "Generating..." : "Generate renewal now"}
                  </Button>
                )}
                <Button size="sm" variant="secondary" disabled={busy} onClick={startEdit}>
                  <Pencil className="h-4 w-4" aria-hidden="true" />
                  Edit plan
                </Button>
                {plan.status === "active" ? (
                  <Button size="sm" variant="secondary" disabled={busy} onClick={() => update.mutate({ status: "paused" })}>
                    Pause
                  </Button>
                ) : (
                  <Button size="sm" variant="secondary" disabled={busy} onClick={() => update.mutate({ status: "active" })}>
                    Resume
                  </Button>
                )}
                {plan.status !== "ended" && (
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={busy}
                    onClick={() => {
                      confirm({ title: "End this plan?", message: "It will stop generating renewal invoices.", confirmLabel: "End plan", danger: true }, () => update.mutate({ status: "ended" }));
                    }}
                  >
                    End plan
                  </Button>
                )}
                {plan.renewal_invoices.length === 0 && can("finance.delete_invoice") && (
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={busy}
                    onClick={() => {
                      confirm({ title: "Delete this plan?", message: "This cannot be undone.", confirmLabel: "Delete plan", danger: true }, () => remove.mutate());
                    }}
                  >
                    Delete plan
                  </Button>
                )}
              </div>
            )}
          </div>

          {editing && form ? (
            <form
              className="space-y-3"
              onSubmit={(e) => {
                e.preventDefault();
                setError("");
                if (!(Number(form.annual_amount) > 0)) return setError("Enter the yearly fee.");
                update.mutate(toPayload(form));
              }}
            >
              <PlanFields form={form} onChange={setForm} />
              <div className="flex justify-end gap-2">
                <Button variant="secondary" onClick={() => setEditing(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={update.isPending}>
                  {update.isPending ? "Saving..." : "Save plan"}
                </Button>
              </div>
            </form>
          ) : (
            <dl className="grid gap-x-6 gap-y-3 text-[15px] sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <dt className="text-[13px] text-muted">Next renewal fee</dt>
                <dd className="font-semibold tabular-nums text-ink">{kes(plan.annual_amount)}</dd>
              </div>
              <div>
                <dt className="text-[13px] text-muted">Next renewal date</dt>
                <dd className="font-semibold text-ink">{formatDate(plan.next_renewal_date)}</dd>
              </div>
              <div>
                <dt className="text-[13px] text-muted">Yearly increase</dt>
                <dd className="font-semibold text-ink">{Number(plan.increase_percent)}%</dd>
              </div>
              <div>
                <dt className="text-[13px] text-muted">Tax</dt>
                <dd className="font-semibold text-ink">{Number(plan.tax_percent)}%</dd>
              </div>
              <div>
                <dt className="text-[13px] text-muted">Draft created</dt>
                <dd className="font-semibold text-ink">{plan.notice_days} days before</dd>
              </div>
              <div className="sm:col-span-2 lg:col-span-3">
                <dt className="text-[13px] text-muted">Covered modules</dt>
                <dd className="text-ink">{plan.covered_modules || "None listed"}</dd>
              </div>
            </dl>
          )}
          {error && <p className="text-[15px] text-red-600">{error}</p>}
        </div>
      </Shell>

      <Shell title={`Renewal invoices (${plan.renewal_invoices.length})`}>
        {plan.renewal_invoices.length === 0 ? (
          <p className="px-4 py-6 text-[15px] text-muted">No renewal invoices generated yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[15px]">
              <thead className="border-b border-line bg-gray-50 text-gray-600">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Reference</th>
                  <th className="px-4 py-2.5 font-medium">Service period</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 text-right font-medium">Total</th>
                </tr>
              </thead>
              <tbody>
                {plan.renewal_invoices.map((r) => (
                  <tr
                    key={r.id}
                    className={`border-b border-line last:border-0 ${r.id === currentInvoiceId ? "bg-brand-50/60" : "even:bg-gray-50/60"}`}
                  >
                    <td className="px-4 py-2.5 font-medium text-ink">
                      <Link href={`/dashboard/invoices/${r.id}`} className="hover:underline">
                        {r.reference}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5 text-gray-600">
                      {r.period_start && r.period_end ? `${formatDate(r.period_start)} to ${formatDate(r.period_end)}` : "-"}
                    </td>
                    <td className="px-4 py-2.5 capitalize text-gray-600">{r.status.replace("_", " ")}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-ink">{kes(r.total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Shell>
    </div>
  );
}

export function RenewalPanel({ invoice }: { invoice: InvoiceWithRenewal }) {
  const { can } = useCan();
  const canEdit = can("finance.edit_invoice");
  const planId = invoice.renewal_plan ?? invoice.plan;

  if (planId) return <PlanView planId={planId} currentInvoiceId={invoice.id} canEdit={canEdit} />;

  if (invoice.status === "draft" || invoice.status === "cancelled") {
    return (
      <Shell title="Yearly renewal">
        <p className="px-4 py-6 text-[15px] text-muted">
          {invoice.status === "draft"
            ? "Issue this invoice before setting up a yearly renewal."
            : "This invoice is cancelled, so it cannot start a renewal plan."}
        </p>
      </Shell>
    );
  }
  if (!canEdit) {
    return (
      <Shell title="Yearly renewal">
        <p className="px-4 py-6 text-[15px] text-muted">No renewal plan has been set up for this invoice.</p>
      </Shell>
    );
  }
  return <SetupForm invoice={invoice} />;
}
