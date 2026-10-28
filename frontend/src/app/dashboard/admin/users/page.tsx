"use client";

import { useEffect, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { fetchUsers, setUserActive } from "@/lib/admin-api";
import { firstError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import type { ExportColumn } from "@/lib/export";
import { UserModal } from "@/components/user-modal";
import { AdminUser } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/field";
import { NumberedPagination } from "@/components/ui/numbered-pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { SortableTh } from "@/components/ui/sortable-th";
import { ExportButtons, PageSizeSelect } from "@/components/ui/table-tools";

const EXPORT_COLUMNS: ExportColumn<AdminUser>[] = [
  { header: "Name", value: (u) => `${u.first_name} ${u.last_name}`.trim() },
  { header: "Email", value: (u) => u.email },
  { header: "Phone", value: (u) => u.phone },
  { header: "Roles", value: (u) => u.roles.map((r) => r.name).join(", ") },
  { header: "Status", value: (u) => (u.is_active ? "Active" : "Inactive") },
  { header: "Last login", value: (u) => formatDateTime(u.last_login) },
];

const TH = "whitespace-nowrap text-[15px]";
const TD = "px-4 py-2.5 align-middle";
const ROW_BTN =
  "inline-flex h-8 items-center rounded px-3 text-[14px] font-medium text-white transition-colors disabled:opacity-50";

export default function UsersPage() {
  const queryClient = useQueryClient();
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [ordering, setOrdering] = useState("first_name");
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<AdminUser | null>(null);
  const [actionError, setActionError] = useState("");

  useEffect(() => {
    const t = setTimeout(() => {
      setSearch(searchInput.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(t);
  }, [searchInput]);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["admin-users", search, page, pageSize, ordering],
    queryFn: () => fetchUsers({ search, page, page_size: pageSize, ordering }),
    placeholderData: keepPreviousData,
  });

  const toggleActive = useMutation({
    mutationFn: (u: AdminUser) => setUserActive(u.id, !u.is_active),
    onSuccess: () => {
      setActionError("");
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    },
    onError: (err) => setActionError(firstError(err)),
  });

  function handleSaved() {
    setCreating(false);
    setEditing(null);
    queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    queryClient.invalidateQueries({ queryKey: ["roles"] });
  }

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
            <h1 className="text-[19px] font-semibold text-ink">Users register</h1>
            <p className="text-[14px] text-muted">Everyone with an account, their roles and sign-in status.</p>
          </div>
          <Button onClick={() => setCreating(true)}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            New user
          </Button>
        </header>

        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <PageSizeSelect
            value={pageSize}
            onChange={(n) => {
              setPageSize(n);
              setPage(1);
            }}
          />
          <div className="flex flex-wrap items-center gap-3">
            <ExportButtons columns={EXPORT_COLUMNS} rows={rows} filename="users" title="Users" />
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400"
                aria-hidden="true"
              />
              <Input
                type="search"
                placeholder="Search name, email…"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                className="w-64 pl-9"
              />
            </div>
          </div>
        </div>

        {actionError && <p className="px-4 pb-2 text-[15px] text-red-600">{actionError}</p>}

        {isError ? (
          <p className="px-4 pb-4 text-[15px] text-red-600">Failed to load users.</p>
        ) : isLoading ? (
          <div className="space-y-2 px-4 pb-4">
            {[0, 1, 2, 3, 4].map((i) => (
              <Skeleton key={i} className="h-8 w-full" />
            ))}
          </div>
        ) : rows.length === 0 ? (
          <div className="px-4 pb-4">
            <EmptyState title="No users found" description={search ? "Try a different search." : undefined} />
          </div>
        ) : (
          <div className="overflow-x-auto border-t border-line">
            <table className="w-full text-left text-[15px]">
              <thead className="border-b border-line bg-gray-50 text-gray-600">
                <tr>
                  <SortableTh label="Name" field="first_name" ordering={ordering} onSort={sortBy} className={TH} />
                  <SortableTh label="Email" field="email" ordering={ordering} onSort={sortBy} className={TH} />
                  <SortableTh label="Phone" field="phone" ordering={ordering} onSort={sortBy} className={TH} />
                  <th className={`px-4 py-3 font-medium ${TH}`}>Roles</th>
                  <SortableTh label="Status" field="is_active" ordering={ordering} onSort={sortBy} className={TH} />
                  <SortableTh label="Last login" field="last_login" ordering={ordering} onSort={sortBy} className={TH} />
                  <th className={`px-4 py-3 text-right font-medium ${TH}`}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((u) => {
                  const shown = u.roles.slice(0, 2);
                  const extra = u.roles.length - shown.length;
                  return (
                    <tr key={u.id} className="border-b border-line last:border-0 even:bg-gray-50/60 hover:bg-brand-50/40">
                      <td className={`${TD} whitespace-nowrap font-medium text-ink`}>
                        {u.first_name} {u.last_name}
                      </td>
                      <td className={`${TD} text-gray-600`}>{u.email}</td>
                      <td className={`${TD} whitespace-nowrap text-gray-600`}>{u.phone || "-"}</td>
                      <td className={TD}>
                        {u.roles.length === 0 && !u.is_superuser ? (
                          <span className="text-gray-400">No roles</span>
                        ) : (
                          <div className="flex items-center gap-1 whitespace-nowrap">
                            {u.is_superuser && (
                              <Badge tone="brand" className="text-[13px]">
                                Superuser
                              </Badge>
                            )}
                            {shown.map((r) => (
                              <Badge key={r.id} className="text-[13px]">
                                {r.name}
                              </Badge>
                            ))}
                            {extra > 0 && (
                              <Badge
                                tone="brand"
                                className="text-[13px]"
                                title={u.roles.slice(2).map((r) => r.name).join(", ")}
                              >
                                +{extra}
                              </Badge>
                            )}
                          </div>
                        )}
                      </td>
                      <td className={TD}>
                        <span
                          className={`inline-flex items-center rounded px-2.5 py-0.5 text-[13px] font-medium text-white ${
                            u.is_active ? "bg-[#28a745]" : "bg-gray-500"
                          }`}
                        >
                          {u.is_active ? "Active" : "Inactive"}
                        </span>
                      </td>
                      <td className={`${TD} whitespace-nowrap text-gray-600`}>{formatDateTime(u.last_login)}</td>
                      <td className={TD}>
                        {!u.is_superuser && (
                          <div className="flex justify-end gap-1.5">
                            <button
                              type="button"
                              onClick={() => setEditing(u)}
                              className={`${ROW_BTN} bg-[#007bff] hover:bg-[#0069d9]`}
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              disabled={toggleActive.isPending}
                              onClick={() => toggleActive.mutate(u)}
                              className={
                                u.is_active
                                  ? `${ROW_BTN} bg-[#dc3545] hover:bg-[#c82333]`
                                  : `${ROW_BTN} bg-[#28a745] hover:bg-[#218838]`
                              }
                            >
                              {u.is_active ? "Deactivate" : "Activate"}
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {data && rows.length > 0 && (
          <div className="border-t border-line px-4 py-3 [&>div]:mt-0">
            <NumberedPagination page={page} pageSize={pageSize} count={data.count} onPageChange={setPage} noun="users" />
          </div>
        )}
      </section>

      {(creating || editing) && (
        <UserModal
          user={editing}
          onClose={() => {
            setCreating(false);
            setEditing(null);
          }}
          onSaved={handleSaved}
        />
      )}
    </div>
  );
}
