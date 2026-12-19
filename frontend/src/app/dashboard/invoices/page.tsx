"use client";

import { Can } from "@/components/can";
import { useEffect, useState } from "react";
import Link from "next/link";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Plus, Repeat, Search } from "lucide-react";
import { fetchInvoices } from "@/lib/finance-api";
import { formatDate, formatMoney } from "@/lib/format";
import { INVOICE_TYPE_LABELS } from "@/lib/invoice-labels";
import type { ExportColumn } from "@/lib/export";
import type { Invoice } from "@/lib/types";
import { buttonClass } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Input, Select } from "@/components/ui/field";
import { NumberedPagination } from "@/components/ui/numbered-pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { SortableTh } from "@/components/ui/sortable-th";
import { StatusBadge } from "@/components/ui/status-badge";
import { ExportButtons, PageSizeSelect } from "@/components/ui/table-tools";

const money = (v: string) => Number(v || 0).toFixed(2);

const EXPORT_COLUMNS: ExportColumn<Invoice>[] = [
  { header: "Reference", value: (i) => i.reference },
  { header: "Client", value: (i) => i.client_name },
  { header: "Type", value: (i) => INVOICE_TYPE_LABELS[i.invoice_type] ?? i.invoice_type },
  { header: "Status", value: (i) => i.status.replace("_", " ") },
  { header: "Issued", value: (i) => formatDate(i.issue_date) },
  { header: "Due", value: (i) => formatDate(i.due_date) },
  { header: "Total (KES)", value: (i) => money(i.total) },
  { header: "Paid (KES)", value: (i) => money(i.amount_paid) },
  { header: "Balance (KES)", value: (i) => money(i.balance_due) },
];

const STATUS_OPTIONS = [
  { value: "", label: "All statuses" },
  { value: "draft", label: "Draft" },
  { value: "unpaid", label: "Unpaid" },
  { value: "partly_paid", label: "Partly paid" },
  { value: "overdue", label: "Overdue" },
  { value: "paid", label: "Paid" },
  { value: "cancelled", label: "Cancelled" },
];

const TH = "whitespace-nowrap text-[0.9rem]";
const TD = "px-4 py-2.5 align-middle";

export default function InvoicesPage() {
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [ordering, setOrdering] = useState("-issue_date");

  useEffect(() => {
    const t = setTimeout(() => {
      setSearch(searchInput.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(t);
  }, [searchInput]);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["invoices", search, status, page, pageSize, ordering],
    queryFn: () =>
      fetchInvoices({
        search: search || undefined,
        status: status || undefined,
        page,
        page_size: pageSize,
        ordering,
      }),
    placeholderData: keepPreviousData,
  });

  function sortBy(next: string) {
    setOrdering(next);
    setPage(1);
  }

  const rows = data?.results ?? [];

  return (
    <div className="p-4 sm:p-6">
      <section className="overflow-hidden rounded-card border border-line bg-surface shadow-card">
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <div>
            <h1 className="text-lg font-semibold text-ink">Invoices register</h1>
            <p className="text-[0.85rem] text-muted">Every invoice with its status and balance.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link href="/dashboard/invoices/renewals" className={buttonClass("secondary")}>
              <Repeat className="h-4 w-4" aria-hidden="true" />
              Upcoming renewals
            </Link>
            <Can code="finance.create_invoice">
              <Link href="/dashboard/invoices/new" className={buttonClass("primary")}>
                <Plus className="h-4 w-4" aria-hidden="true" />
                New invoice
              </Link>
            </Can>
          </div>
        </header>

        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex flex-wrap items-center gap-3">
            <PageSizeSelect
              value={pageSize}
              onChange={(n) => {
                setPageSize(n);
                setPage(1);
              }}
            />
            <div className="w-40">
            <Select
              aria-label="Filter by status"
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                setPage(1);
              }}
              className="py-1.5"
            >
              {STATUS_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </Select>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <ExportButtons columns={EXPORT_COLUMNS} rows={rows} filename="invoices" title="Invoices" />
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400"
                aria-hidden="true"
              />
              <Input
                type="search"
                placeholder="Search reference, client…"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                className="w-64 pl-9"
              />
            </div>
          </div>
        </div>

        {isError ? (
          <p className="px-4 pb-4 text-[0.9rem] text-red-600">Failed to load invoices.</p>
        ) : isLoading ? (
          <div className="space-y-2 px-4 pb-4">
            {[0, 1, 2, 3, 4].map((i) => (
              <Skeleton key={i} className="h-8 w-full" />
            ))}
          </div>
        ) : rows.length === 0 ? (
          <div className="px-4 pb-4">
            <EmptyState
              title="No invoices found"
              description={search || status ? "Try a different search or filter." : undefined}
            />
          </div>
        ) : (
          <div className="overflow-x-auto border-t border-line">
            <table className="w-full text-left text-[0.9rem]">
              <thead className="border-b border-line bg-gray-50 text-gray-600">
                <tr>
                  <SortableTh label="Reference" field="reference" ordering={ordering} onSort={sortBy} className={TH} />
                  <SortableTh label="Client" field="client__name" ordering={ordering} onSort={sortBy} className={TH} />
                  <th className={`px-4 py-3 font-medium ${TH}`}>Type</th>
                  <SortableTh label="Status" field="status" ordering={ordering} onSort={sortBy} className={TH} />
                  <SortableTh label="Issued" field="issue_date" ordering={ordering} onSort={sortBy} className={TH} />
                  <SortableTh label="Due" field="due_date" ordering={ordering} onSort={sortBy} className={TH} />
                  <th className={`px-4 py-3 text-right font-medium ${TH}`}>Total</th>
                  <th className={`px-4 py-3 text-right font-medium ${TH}`}>Balance</th>
                  <th className={`px-4 py-3 text-right font-medium ${TH}`}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((inv) => (
                  <tr
                    key={inv.id}
                    className="border-b border-line last:border-0 even:bg-gray-50/60 hover:bg-brand-50/40"
                  >
                    <td className={`${TD} whitespace-nowrap font-medium text-ink`}>
                      <Link href={`/dashboard/invoices/${inv.id}`} className="hover:underline">
                        {inv.reference}
                      </Link>
                    </td>
                    <td className={`${TD} text-gray-600`}>{inv.client_name}</td>
                    <td className={`${TD} whitespace-nowrap text-gray-600`}>
                      {INVOICE_TYPE_LABELS[inv.invoice_type] ?? inv.invoice_type}
                    </td>
                    <td className={TD}>
                      <StatusBadge status={inv.status} className="text-xs" />
                    </td>
                    <td className={`${TD} whitespace-nowrap text-gray-600`}>{formatDate(inv.issue_date)}</td>
                    <td className={`${TD} whitespace-nowrap text-gray-600`}>{formatDate(inv.due_date)}</td>
                    <td className={`${TD} whitespace-nowrap text-right tabular-nums text-gray-600`}>
                      {formatMoney(inv.total)}
                    </td>
                    <td className={`${TD} whitespace-nowrap text-right tabular-nums font-medium text-ink`}>
                      {formatMoney(inv.balance_due)}
                    </td>
                    <td className={TD}>
                      <div className="flex justify-end gap-1.5">
                        <Link href={`/dashboard/invoices/${inv.id}`} className={buttonClass("info", "sm")}>
                          View
                        </Link>
                        <Link href={`/dashboard/invoices/${inv.id}/print`} className={buttonClass("secondary", "sm")}>
                          Print
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {data && rows.length > 0 && (
          <div className="border-t border-line px-4 py-3 [&>div]:mt-0">
            <NumberedPagination
              page={page}
              pageSize={pageSize}
              count={data.count}
              onPageChange={setPage}
              noun="invoices"
            />
          </div>
        )}
      </section>
    </div>
  );
}
