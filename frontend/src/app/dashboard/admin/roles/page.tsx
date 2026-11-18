"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { deleteRole, fetchRoles } from "@/lib/admin-api";
import { firstError } from "@/lib/errors";
import type { Role } from "@/lib/types";
import { RoleModal, type RoleModalMode } from "@/components/role-modal";
import { Can } from "@/components/can";

const PROTECTED = ["super-admin", "administrator"];

const ACTION_BTN =
  "inline-flex items-center justify-center rounded-md px-3 py-1.5 text-xs font-medium text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-100";

export default function RolesPage() {
  const qc = useQueryClient();
  const [modal, setModal] = useState<{ role: Role | null; mode: RoleModalMode } | null>(null);
  const [search, setSearch] = useState("");
  const [pageSize, setPageSize] = useState(10);
  const [page, setPage] = useState(1);
  const [actionError, setActionError] = useState("");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["roles"],
    queryFn: fetchRoles,
  });

  const remove = useMutation({
    mutationFn: (id: number) => deleteRole(id),
    onSuccess: () => {
      setActionError("");
      qc.invalidateQueries({ queryKey: ["roles"] });
    },
    onError: (e) => setActionError(firstError(e)),
  });

  const all = data?.results ?? [];
  const filtered = all.filter((r) =>
    r.name.toLowerCase().includes(search.trim().toLowerCase()),
  );

  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const current = Math.min(page, pages);
  const rows = filtered.slice((current - 1) * pageSize, current * pageSize);
  const from = filtered.length === 0 ? 0 : (current - 1) * pageSize + 1;
  const to = Math.min(current * pageSize, filtered.length);

  function deleteReason(r: Role) {
    if (PROTECTED.includes(r.slug) || r.is_system) return "System roles cannot be deleted";
    if (r.user_count > 0) return "Remove this role from its users first";
    return "";
  }

  return (
    <div className="p-4 sm:p-6">
      <section className="overflow-hidden rounded-md border border-[#dee2e6] bg-white shadow-sm">
        {/* Header */}
        <header className="flex items-center justify-between gap-3 border-b border-[#dee2e6] px-4 py-3">
          <h1 className="text-base font-semibold text-[#212529]">Roles</h1>

          <Can code="administration.add_roles">
            <button
              type="button"
              onClick={() => setModal({ role: null, mode: "new" })}
              className="inline-flex items-center gap-2 rounded-md bg-[#0879ed] px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-[#0668ce]"
            >
              <Plus className="h-4 w-4" />
              Add role
            </button>
          </Can>
        </header>

        {/* Table controls */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#dee2e6] px-4 py-3 text-[13px] text-[#212529]">
          <label className="flex items-center gap-2">
            Show
            <select
              value={pageSize}
              onChange={(e) => {
                setPageSize(Number(e.target.value));
                setPage(1);
              }}
              className="h-10 rounded-md border border-[#ced4da] bg-white px-3 text-sm outline-none focus:border-[#80bdff] focus:ring-2 focus:ring-[#007bff]/20"
            >
              {[10, 25, 50].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
            entries
          </label>

          <label className="flex items-center gap-2">
            Search:
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              className="h-10 w-56 rounded-md border border-[#ced4da] bg-white px-3 text-sm outline-none focus:border-[#80bdff] focus:ring-2 focus:ring-[#007bff]/20"
            />
          </label>
        </div>

        {actionError && (
          <p className="px-4 py-2 text-sm text-red-600">{actionError}</p>
        )}

        {isLoading && (
          <p className="px-4 py-6 text-sm text-gray-500">Loading roles...</p>
        )}

        {isError && (
          <p className="px-4 py-6 text-sm text-red-600">Failed to load roles.</p>
        )}

        {/* Roles table */}
        {data && (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[13px]">
              <thead>
                <tr className="border-b border-[#dee2e6] bg-white">
                  <th className="px-4 py-3 font-semibold text-[#212529]">Name</th>
                  <th className="px-4 py-3 font-semibold text-[#212529]">Status</th>
                  <th className="px-4 py-3 font-semibold text-[#212529]">Action</th>
                </tr>
              </thead>

              <tbody>
                {rows.map((r) => {
                  const protectedRole = PROTECTED.includes(r.slug);
                  const reason = deleteReason(r);

                  return (
                    <tr
                      key={r.id}
                      className="border-b border-[#dee2e6] odd:bg-[#f1f1f1] even:bg-white"
                    >
                      <td className="whitespace-nowrap px-4 py-3 font-medium text-[#212529]">
                        {r.name}
                      </td>

                      <td className="whitespace-nowrap px-4 py-3">
                        <span className="inline-flex rounded-[4px] bg-[#28a745] px-2 py-0.5 text-[11px] font-semibold text-white">
                          Active
                        </span>
                      </td>

                      <td className="px-4 py-2.5">
                        <div className="grid w-full max-w-[360px] grid-cols-3 gap-2">
                          <Can code="administration.edit_role_names">
                          <button
                            type="button"
                            className={`${ACTION_BTN} bg-[#007bff]`}
                            disabled={r.is_system || protectedRole}
                            title={
                              r.is_system || protectedRole
                                ? "The name of a system role is fixed"
                                : "Edit role"
                            }
                            onClick={() => setModal({ role: r, mode: "details" })}
                          >
                            Edit
                          </button>
                          </Can>

                          <button
                            type="button"
                            className={`${ACTION_BTN} bg-[#17a2b8]`}
                            onClick={() => setModal({ role: r, mode: "permissions" })}
                          >
                            {protectedRole ? "View roles" : "Roles"}
                          </button>

                          <Can code="administration.delete_roles">
                          <button
                            type="button"
                            className={`${ACTION_BTN} bg-[#dc3545]`}
                            disabled={!!reason || remove.isPending}
                            title={reason || "Delete role"}
                            onClick={() => {
                              if (window.confirm(`Delete the role "${r.name}"?`)) {
                                remove.mutate(r.id);
                              }
                            }}
                          >
                            Delete
                          </button>
                          </Can>
                        </div>
                      </td>
                    </tr>
                  );
                })}

                {rows.length === 0 && (
                  <tr>
                    <td
                      colSpan={3}
                      className="px-4 py-8 text-center text-sm text-gray-500"
                    >
                      No roles found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}

        {/* Footer and pagination */}
        {data && (
          <footer className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-[13px] text-[#6c757d]">
            <span>
              Showing {from} to {to} of {filtered.length} entries
            </span>

            <div className="flex items-center">
              <button
                type="button"
                disabled={current <= 1}
                onClick={() => setPage(current - 1)}
                className="rounded-l-md border border-[#dee2e6] px-3 py-2 text-sm hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-100"
              >
                Previous
              </button>

              <span className="border-y border-[#0879ed] bg-[#0879ed] px-3.5 py-2 text-sm text-white">
                {current}
              </span>

              <button
                type="button"
                disabled={current >= pages}
                onClick={() => setPage(current + 1)}
                className="rounded-r-md border border-[#dee2e6] px-3 py-2 text-sm hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-100"
              >
                Next
              </button>
            </div>
          </footer>
        )}

        <div className="border-t border-[#dee2e6] bg-[#f8f9fa] px-4 py-3 text-[13px] text-[#343a40]">
          Roles
        </div>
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
