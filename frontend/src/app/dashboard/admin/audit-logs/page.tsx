"use client";

import { Fragment, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { fetchAuditLogs, fetchAuditModelLabels, fetchUsers } from "@/lib/admin-api";

const ACTIONS = [
  { value: "create", label: "Create" },
  { value: "update", label: "Update" },
  { value: "delete", label: "Delete" },
  { value: "login", label: "Login" },
  { value: "login_failed", label: "Login failed" },
  { value: "logout", label: "Logout" },
];

const ACTION_STYLES: Record<string, string> = {
  create: "bg-green-100 text-green-700",
  update: "bg-blue-100 text-blue-700",
  delete: "bg-red-100 text-red-700",
  login: "bg-gray-100 text-gray-700",
  login_failed: "bg-amber-100 text-amber-800",
  logout: "bg-gray-100 text-gray-500",
};

const controlClass =
  "rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none";

export default function AuditLogsPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [action, setAction] = useState("");
  const [modelLabel, setModelLabel] = useState("");
  const [actorId, setActorId] = useState("");
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["audit-logs", page, search, action, modelLabel, actorId],
    queryFn: () =>
      fetchAuditLogs({
        page,
        search,
        action,
        model_label: modelLabel,
        actor: actorId ? Number(actorId) : undefined,
      }),
    placeholderData: keepPreviousData,
  });

  const { data: modelLabels } = useQuery({
    queryKey: ["audit-model-labels"],
    queryFn: fetchAuditModelLabels,
  });

  const { data: users } = useQuery({
    queryKey: ["admin-users", ""],
    queryFn: () => fetchUsers(),
  });

  function changeFilter(apply: () => void) {
    apply();
    setPage(1);
    setExpandedId(null);
  }

  function clearFilters() {
    setSearch("");
    setAction("");
    setModelLabel("");
    setActorId("");
    setPage(1);
  }

  const hasFilters = !!(search || action || modelLabel || actorId);

  return (
    <div className="p-8">
      <div className="mb-6">
        <h1 className="text-xl font-semibold text-gray-900">Audit Logs</h1>
        <p className="mt-1 text-sm text-gray-500">
          A read-only record of who did what, and when.
        </p>
      </div>

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <input
          type="text"
          placeholder="Search object or actor email..."
          value={search}
          onChange={(e) => changeFilter(() => setSearch(e.target.value))}
          className={`${controlClass} w-64`}
        />
        <select
          value={action}
          onChange={(e) => changeFilter(() => setAction(e.target.value))}
          className={controlClass}
        >
          <option value="">All actions</option>
          {ACTIONS.map((a) => (
            <option key={a.value} value={a.value}>
              {a.label}
            </option>
          ))}
        </select>
        <select
          value={modelLabel}
          onChange={(e) => changeFilter(() => setModelLabel(e.target.value))}
          className={controlClass}
        >
          <option value="">All models</option>
          {(modelLabels ?? []).map((label) => (
            <option key={label} value={label}>
              {label}
            </option>
          ))}
        </select>
        <select
          value={actorId}
          onChange={(e) => changeFilter(() => setActorId(e.target.value))}
          className={controlClass}
        >
          <option value="">All actors</option>
          {(users?.results ?? []).map((u) => (
            <option key={u.id} value={u.id}>
              {u.email}
            </option>
          ))}
        </select>
        {hasFilters && (
          <button
            onClick={clearFilters}
            className="text-sm font-medium text-gray-600 underline hover:text-gray-900"
          >
            Clear filters
          </button>
        )}
      </div>

      {isLoading && <p className="text-sm text-gray-500">Loading...</p>}
      {isError && <p className="text-sm text-red-600">Failed to load audit logs.</p>}

      {data && (
        <>
          <div className="overflow-hidden rounded-lg border border-gray-200 bg-white">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-gray-200 bg-gray-50 text-gray-500">
                <tr>
                  <th className="px-4 py-3 font-medium">When</th>
                  <th className="px-4 py-3 font-medium">Actor</th>
                  <th className="px-4 py-3 font-medium">Action</th>
                  <th className="px-4 py-3 font-medium">Model</th>
                  <th className="px-4 py-3 font-medium">Object</th>
                  <th className="px-4 py-3 font-medium">IP</th>
                  <th className="px-4 py-3 font-medium"></th>
                </tr>
              </thead>
              <tbody>
                {data.results.map((log) => {
                  const expandable = !!log.changes;
                  const open = expandedId === log.id;
                  return (
                    <Fragment key={log.id}>
                      <tr className="border-b border-gray-100 last:border-0 hover:bg-gray-50">
                        <td className="whitespace-nowrap px-4 py-3 text-gray-600">
                          {new Date(log.created_at).toLocaleString()}
                        </td>
                        <td className="px-4 py-3 text-gray-900">
                          {log.actor_email || <span className="text-gray-400">System</span>}
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className={`rounded-full px-2 py-1 text-xs font-medium ${
                              ACTION_STYLES[log.action] ?? "bg-gray-100 text-gray-700"
                            }`}
                          >
                            {log.action.replace("_", " ")}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-gray-600">{log.model_label || "n/a"}</td>
                        <td className="max-w-xs truncate px-4 py-3 text-gray-900">
                          {log.object_repr || "n/a"}
                        </td>
                        <td className="px-4 py-3 text-gray-500">{log.ip_address ?? "n/a"}</td>
                        <td className="px-4 py-3 text-right">
                          {expandable && (
                            <button
                              onClick={() => setExpandedId(open ? null : log.id)}
                              className="rounded-md border border-gray-300 px-3 py-1 text-xs font-medium text-gray-700 hover:bg-gray-100"
                            >
                              {open ? "Hide" : "Changes"}
                            </button>
                          )}
                        </td>
                      </tr>
                      {open && (
                        <tr className="border-b border-gray-100 bg-gray-50">
                          <td colSpan={7} className="px-4 py-3">
                            <pre className="overflow-x-auto rounded-md bg-white p-3 text-xs text-gray-800">
                              {JSON.stringify(log.changes, null, 2)}
                            </pre>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
                {data.results.length === 0 && (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-gray-400">
                      No audit entries match these filters.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          <div className="mt-4 flex items-center justify-between text-sm text-gray-600">
            <span>
              {data.count} {data.count === 1 ? "entry" : "entries"}, page {page}
            </span>
            <div className="flex gap-2">
              <button
                disabled={!data.previous}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded-md border border-gray-300 px-3 py-1 font-medium text-gray-700 hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-40"
              >
                Previous
              </button>
              <button
                disabled={!data.next}
                onClick={() => setPage((p) => p + 1)}
                className="rounded-md border border-gray-300 px-3 py-1 font-medium text-gray-700 hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}