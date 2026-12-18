"use client";

import { useEffect, useState } from "react";
import { isAxiosError } from "axios";
import { useRouter } from "next/navigation";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { fetchSalesOrderPage } from "@/lib/sales-api";
import { createProjectFromSalesOrder } from "@/lib/projects-api";
import { formatDate, formatMoney } from "@/lib/format";
import type { ExportColumn } from "@/lib/export";
import { SalesOrder } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Input, Select } from "@/components/ui/field";
import { NumberedPagination } from "@/components/ui/numbered-pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { SortableTh } from "@/components/ui/sortable-th";
import { StatusBadge } from "@/components/ui/status-badge";
import { ExportButtons, PageSizeSelect } from "@/components/ui/table-tools";

const EXPORT_COLUMNS: ExportColumn<SalesOrder>[] = [
  { header: "Reference", value: (o) => o.reference },
  { header: "Client", value: (o) => o.client_name },
  { header: "Quotation", value: (o) => o.quotation_reference },
  { header: "Status", value: (o) => o.status.replace("_", " ") },
  { header: "Order date", value: (o) => formatDate(o.order_date) },
  { header: "Total (KES)", value: (o) => Number(o.total_value || 0).toFixed(2) },
];

const STATUS_OPTIONS = [
  { value: "", label: "All statuses" },
  { value: "pending", label: "Pending" },
  { value: "confirmed", label: "Confirmed" },
  { value: "in_progress", label: "In progress" },
  { value: "completed", label: "Completed" },
  { value: "cancelled", label: "Cancelled" },
];

const TH = "whitespace-nowrap text-[0.9rem]";
const TD = "px-4 py-2.5 align-middle";

export default function SalesOrdersPage() {
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [ordering, setOrdering] = useState("-order_date");
  const [creatingFor, setCreatingFor] = useState<SalesOrder | null>(null);

  useEffect(() => {
    const t = setTimeout(() => {
      setSearch(searchInput.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(t);
  }, [searchInput]);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["sales-orders", search, status, page, pageSize, ordering],
    queryFn: () =>
      fetchSalesOrderPage({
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
        <header className="border-b border-line px-4 py-3">
          <h1 className="text-lg font-semibold text-ink">Sales orders register</h1>
          <p className="text-[0.85rem] text-muted">Confirmed orders and the projects started from them.</p>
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
            <ExportButtons columns={EXPORT_COLUMNS} rows={rows} filename="sales-orders" title="Sales orders" />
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
          <p className="px-4 pb-4 text-[0.9rem] text-red-600">Failed to load sales orders.</p>
        ) : isLoading ? (
          <div className="space-y-2 px-4 pb-4">
            {[0, 1, 2, 3, 4].map((i) => (
              <Skeleton key={i} className="h-8 w-full" />
            ))}
          </div>
        ) : rows.length === 0 ? (
          <div className="px-4 pb-4">
            <EmptyState
              title="No sales orders found"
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
                  <th className={`px-4 py-3 font-medium ${TH}`}>Quotation</th>
                  <SortableTh label="Status" field="status" ordering={ordering} onSort={sortBy} className={TH} />
                  <SortableTh label="Order date" field="order_date" ordering={ordering} onSort={sortBy} className={TH} />
                  <th className={`px-4 py-3 text-right font-medium ${TH}`}>
                    <button
                      type="button"
                      onClick={() => sortBy(ordering === "total_value" ? "-total_value" : "total_value")}
                      className="hover:text-ink"
                    >
                      Total {ordering === "total_value" ? "↑" : ordering === "-total_value" ? "↓" : ""}
                    </button>
                  </th>
                  <th className={`px-4 py-3 text-right font-medium ${TH}`}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((order) => (
                  <tr
                    key={order.id}
                    className="border-b border-line last:border-0 even:bg-gray-50/60 hover:bg-brand-50/40"
                  >
                    <td className={`${TD} whitespace-nowrap font-medium text-ink`}>{order.reference}</td>
                    <td className={`${TD} text-gray-600`}>{order.client_name}</td>
                    <td className={`${TD} whitespace-nowrap text-gray-600`}>{order.quotation_reference}</td>
                    <td className={TD}>
                      <StatusBadge status={order.status} className="text-xs" />
                    </td>
                    <td className={`${TD} whitespace-nowrap text-gray-600`}>{formatDate(order.order_date)}</td>
                    <td className={`${TD} whitespace-nowrap text-right tabular-nums text-gray-600`}>
                      {formatMoney(order.total_value)}
                    </td>
                    <td className={TD}>
                      <div className="flex justify-end">
                        {order.status !== "in_progress" && order.status !== "completed" && (
                          <Button variant="info" size="sm" onClick={() => setCreatingFor(order)}>
                            Create project
                          </Button>
                        )}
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
              noun="sales orders"
            />
          </div>
        )}
      </section>

      {creatingFor && <CreateProjectModal salesOrder={creatingFor} onClose={() => setCreatingFor(null)} />}
    </div>
  );
}

function CreateProjectModal({
  salesOrder,
  onClose,
}: {
  salesOrder: SalesOrder;
  onClose: () => void;
}) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [name, setName] = useState(`${salesOrder.client_name} Project`);
  const [startDate, setStartDate] = useState(new Date().toISOString().slice(0, 10));
  const [deadline, setDeadline] = useState("");
  const [error, setError] = useState("");

  const mutation = useMutation({
    mutationFn: () =>
      createProjectFromSalesOrder({
        sales_order: salesOrder.id,
        name,
        start_date: startDate || undefined,
        deadline: deadline || undefined,
      }),
    onSuccess: (project) => {
      queryClient.invalidateQueries({ queryKey: ["sales-orders"] });
      router.push(`/dashboard/projects/${project.id}`);
    },
    onError: (err: unknown) => {
      if (isAxiosError(err) && err.response?.status === 400) {
        setError("This sales order already has a project.");
      } else {
        setError("Failed to create project.");
      }
    },
  });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    mutation.mutate();
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4">
      <div className="w-full max-w-md rounded-lg bg-white p-6 shadow-lg">
        <h2 className="mb-1 text-lg font-semibold text-gray-900">Create Project</h2>
        <p className="mb-4 text-sm text-gray-500">
          From sales order {salesOrder.reference}.
        </p>
        <form onSubmit={handleSubmit} className="space-y-3">
          <div>
            <label className="mb-1 block text-sm font-medium text-gray-700">
              Project name
            </label>
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-gray-700">
              Start date
            </label>
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-gray-700">
              Deadline
            </label>
            <input
              type="date"
              value={deadline}
              onChange={(e) => setDeadline(e.target.value)}
              className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none"
            />
          </div>
          {error && <p className="text-sm text-red-600">{error}</p>}
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-md border border-gray-300 px-4 py-2 text-sm text-gray-700 hover:bg-gray-100"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={mutation.isPending}
              className="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-800 disabled:opacity-50"
            >
              {mutation.isPending ? "Creating..." : "Create Project"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
