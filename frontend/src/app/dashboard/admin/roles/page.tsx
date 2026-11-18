"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { deleteRole, fetchRoles } from "@/lib/admin-api";
import { firstError } from "@/lib/errors";
import type { Role } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { StatusBadge } from "@/components/ui/status-badge";
import { RoleModal, type RoleModalMode } from "@/components/role-modal";

const PROTECTED = ["super-admin", "administrator"];
const TH = "whitespace-nowrap px-4 py-3 font-semibold text-ink";
const TD = "px-4 py-2.5";
const ROLES_BTN =
  "inline-flex items-center justify-center rounded-control bg-[#17a2b8] px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-[#138496]";

export default function RolesPage() {
  const qc = useQueryClient();
  const [modal, setModal] = useState<{ role: Role | null; mode: RoleModalMode } | null>(null);
  const [search, setSearch] = useState("");
  const [pageSize, setPageSize] = useState(10);
  const [page, setPage] = useState(1);
  const [actionError, setActionError] = useState("");

  const { data, isLoading, isError } = useQuery({ queryKey: ["roles"], queryFn: fetchRoles });

  const remove = useMutation({
    mutationFn: (id: number) => deleteRole(id),
    onSuccess: () => {
      setActionError("");
      qc.invalidateQueries({ queryKey: ["roles"] });
    },
    onError: (e) => setActionError(firstError(e)),
  });

  const all = data?.results ?? [];
  const filtered = all.filter((r) => r.name.toLowerCase().includes(search.trim().toLowerCase()));
  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const current = Math.min(page, pages);
  const rows = filtered.slice((current - 1) * pageSize, current * pageSize);
  const from = filtered.length === 0 ? 0 : (current - 1) * pageSize + 1;

  function deleteReason(r: Role) {
    if (PROTECTED.includes(r.slug) || r.is_system) return "System roles cannot be deleted";
    if (r.user_count > 0) return "Remove this role from its users first";
    return "";
  }

  return (
    <div className="p-4 sm:p-6">
      <section className="overflow-hidden rounded-card border border-line bg-surface shadow-card">
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <h1 className="text-[19px] font-semibold text-ink">Roles</h1>
          <Button variant="info" onClick={() => setModal({ role: null, mode: "new" })}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Add role
          </Button>
        </header>

        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <label className="flex items-center gap-2 text-[15px] text-gray-700">
            Show
            <Select
              value={pageSize}
              onChange={(e) => {
                setPageSize(Number(e.target.value));
                setPage(1);
              }}
              className="w-20"
            >
              {[10, 25, 50].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </Select>
            entries
          </label>
          <label className="flex items-center gap-2 text-[15px] text-gray-700">
            Search:
            <Input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              className="w-56"
            />
          </label>
        </div>

        {actionError && <p className="px-4 pb-3 text-[14px] text-red-600">{actionError}</p>}
        {isLoading && <p className="px-4 pb-4 text-[15px] text-muted">Loading…</p>}
        {isError && <p className="px-4 pb-4 text-[15px] text-red-600">Failed to load roles.</p>}

        {data && (
          <div className="overflow-x-auto border-t border-line">
            <table className="w-full text-left text-[15px]">
              <thead className="border-b border-line bg-gray-50">
                <tr>
                  <th className={TH}>Name</th>
                  <th className={TH}>Status</th>
                  <th className={TH}>Action</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const protectedRole = PROTECTED.includes(r.slug);
                  const reason = deleteReason(r);
                  return (
                    <tr key={r.id} className="border-b border-line last:border-0 even:bg-gray-50/60 hover:bg-brand-50/40">
                      <td className={`${TD} font-medium text-ink`}>{r.name}</td>
                      <td className={TD}>
                        <StatusBadge status="active" className="text-[13px]" />
                      </td>
                      <td className={TD}>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Button
                            variant="info"
                            size="sm"
                            disabled={r.is_system || protectedRole}
                            title={r.is_system || protectedRole ? "The name of a system role is fixed" : undefined}
                            onClick={() => setModal({ role: r, mode: "details" })}
                          >
                            Edit
                          </Button>
                          <button type="button" className={ROLES_BTN} onClick={() => setModal({ role: r, mode: "permissions" })}>
                            {protectedRole ? "View roles" : "Roles"}
                          </button>
                          <Button
                            variant="danger"
                            size="sm"
                            disabled={!!reason || remove.isPending}
                            title={reason || undefined}
                            onClick={() => {
                              if (window.confirm(`Delete the role "${r.name}"?`)) remove.mutate(r.id);
                            }}
                          >
                            Delete
                          </Button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
                {rows.length === 0 && (
                  <tr>
                    <td colSpan={3} className="px-4 py-6 text-center text-muted">
                      No roles found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}

        {data && (
          <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-3 text-[14px] text-muted">
            <span>
              Showing {from} to {Math.min(current * pageSize, filtered.length)} of {filtered.length} entries
            </span>
            <div className="flex items-center gap-1">
              <Button variant="secondary" size="sm" disabled={current <= 1} onClick={() => setPage(current - 1)}>
                Previous
              </Button>
              <span className="rounded-control bg-info px-3 py-1.5 text-xs font-medium text-white">{current}</span>
              <Button variant="secondary" size="sm" disabled={current >= pages} onClick={() => setPage(current + 1)}>
                Next
              </Button>
            </div>
          </footer>
        )}
      </section>

      {modal && (
        <RoleModal
          key={`${modal.mode}-${modal.role?.id ?? "new"}`}
          role={modal.role}
          mode={modal.mode}
          onClose={() => setModal(null)}
        />
      )}
    </div>
  );
}
