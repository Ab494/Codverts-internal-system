"use client";

import { Can } from "@/components/can";
import { useEffect, useState } from "react";
import Link from "next/link";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { fetchClients } from "@/lib/clients-api";
import { formatDate } from "@/lib/format";
import type { ExportColumn } from "@/lib/export";
import type { Client } from "@/lib/types";
import { buttonClass } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Input, Select } from "@/components/ui/field";
import { NumberedPagination } from "@/components/ui/numbered-pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { SortableTh } from "@/components/ui/sortable-th";
import { StatusBadge } from "@/components/ui/status-badge";
import { ExportButtons, PageSizeSelect } from "@/components/ui/table-tools";

const EXPORT_COLUMNS: ExportColumn<Client>[] = [
  { header: "Company", value: (c) => c.name },
  { header: "Status", value: (c) => c.status },
  { header: "Industry", value: (c) => c.industry },
  { header: "Account manager", value: (c) => c.account_manager_name },
  { header: "Updated", value: (c) => formatDate(c.updated_at) },
];

const STATUS_OPTIONS = [
  { value: "", label: "All statuses" },
  { value: "lead", label: "Lead" },
  { value: "active", label: "Active" },
  { value: "inactive", label: "Inactive" },
  { value: "archived", label: "Archived" },
];

const TH = "whitespace-nowrap text-[0.9rem]";
const TD = "px-4 py-2.5 align-middle";

export default function ClientsPage() {
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [ordering, setOrdering] = useState("name");

  useEffect(() => {
    const t = setTimeout(() => {
      setSearch(searchInput.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(t);
  }, [searchInput]);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["clients", search, status, page, pageSize, ordering],
    queryFn: () =>
      fetchClients({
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
            <h1 className="text-lg font-semibold text-ink">Clients register</h1>
            <p className="text-[0.85rem] text-muted">Every client, their status and who looks after them.</p>
          </div>
          <Can code="clients.add_client">
            <Link href="/dashboard/clients/new" className={buttonClass("primary")}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              New client
            </Link>
          </Can>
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
            <ExportButtons columns={EXPORT_COLUMNS} rows={rows} filename="clients" title="Clients" />
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400"
                aria-hidden="true"
              />
              <Input
                type="search"
                placeholder="Search company, email, phone…"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                className="w-64 pl-9"
              />
            </div>
          </div>
        </div>

        {isError ? (
          <p className="px-4 pb-4 text-[0.9rem] text-red-600">Failed to load clients.</p>
        ) : isLoading ? (
          <div className="space-y-2 px-4 pb-4">
            {[0, 1, 2, 3, 4].map((i) => (
              <Skeleton key={i} className="h-8 w-full" />
            ))}
          </div>
        ) : rows.length === 0 ? (
          <div className="px-4 pb-4">
            <EmptyState
              title="No clients found"
              description={search || status ? "Try a different search or filter." : undefined}
            />
          </div>
        ) : (
          <div className="overflow-x-auto border-t border-line">
            <table className="w-full text-left text-[0.9rem]">
              <thead className="border-b border-line bg-gray-50 text-gray-600">
                <tr>
                  <SortableTh label="Company" field="name" ordering={ordering} onSort={sortBy} className={TH} />
                  <SortableTh label="Status" field="status" ordering={ordering} onSort={sortBy} className={TH} />
                  <SortableTh label="Industry" field="industry" ordering={ordering} onSort={sortBy} className={TH} />
                  <th className={`px-4 py-3 font-medium ${TH}`}>Account manager</th>
                  <SortableTh label="Updated" field="updated_at" ordering={ordering} onSort={sortBy} className={TH} />
                  <th className={`px-4 py-3 text-right font-medium ${TH}`}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((client) => (
                  <tr
                    key={client.id}
                    className="border-b border-line last:border-0 even:bg-gray-50/60 hover:bg-brand-50/40"
                  >
                    <td className={`${TD} font-medium text-ink`}>
                      <Link href={`/dashboard/clients/${client.id}`} className="hover:underline">
                        {client.name}
                      </Link>
                    </td>
                    <td className={TD}>
                      <StatusBadge status={client.status} className="text-xs" />
                    </td>
                    <td className={`${TD} text-gray-600`}>{client.industry || "-"}</td>
                    <td className={`${TD} text-gray-600`}>{client.account_manager_name || "Unassigned"}</td>
                    <td className={`${TD} whitespace-nowrap text-gray-600`}>{formatDate(client.updated_at)}</td>
                    <td className={TD}>
                      <div className="flex justify-end gap-1.5">
                        <Link href={`/dashboard/clients/${client.id}`} className={buttonClass("info", "sm")}>
                          View
                        </Link>
                        <Can code="clients.edit_client">
                          <Link href={`/dashboard/clients/${client.id}/edit`} className={buttonClass("secondary", "sm")}>
                            Edit
                          </Link>
                        </Can>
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
              noun="clients"
            />
          </div>
        )}
      </section>
    </div>
  );
}
