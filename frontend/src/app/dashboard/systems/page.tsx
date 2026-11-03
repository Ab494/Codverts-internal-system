"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { fetchSystems } from "@/lib/systems-api";
import type { System } from "@/lib/types";
import { SystemModal } from "@/components/system-modal";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";

export default function SystemsPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<System | null>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["systems", search],
    queryFn: () => fetchSystems(search || undefined),
  });

  function handleSaved() {
    setCreating(false);
    setEditing(null);
    queryClient.invalidateQueries({ queryKey: ["systems"] });
  }

  const rows = data?.results ?? [];

  return (
    <div className="p-4 sm:p-6">
      <section className="overflow-hidden rounded-card border border-line bg-surface shadow-card">
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <div>
            <h1 className="text-[19px] font-semibold text-ink">Systems register</h1>
            <p className="text-[14px] text-muted">
              Every system Codverts builds or runs, with its modules and the clients using it.
            </p>
          </div>
          <Button onClick={() => setCreating(true)}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            New system
          </Button>
        </header>

        <div className="flex items-center justify-end px-4 py-3">
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400"
              aria-hidden="true"
            />
            <Input
              type="search"
              placeholder="Search systems…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-64 pl-9"
            />
          </div>
        </div>

        {isError ? (
          <p className="px-4 pb-4 text-[15px] text-red-600">Failed to load systems.</p>
        ) : isLoading ? (
          <div className="space-y-2 px-4 pb-4">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-8 w-full" />
            ))}
          </div>
        ) : rows.length === 0 ? (
          <div className="px-4 pb-4">
            <EmptyState
              title={search ? "No systems found" : "No systems yet"}
              description={search ? "Try a different search." : "Add the first one with New system."}
            />
          </div>
        ) : (
          <div className="overflow-x-auto border-t border-line">
            <table className="w-full text-left text-[15px]">
              <thead className="border-b border-line bg-gray-50 text-gray-600">
                <tr>
                  {["Name", "Type", "Status", "Owner", "Modules", "Deployments"].map((h) => (
                    <th key={h} className="whitespace-nowrap px-4 py-3 font-medium">
                      {h}
                    </th>
                  ))}
                  <th className="px-4 py-3 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((s) => (
                  <tr key={s.id} className="border-b border-line last:border-0 even:bg-gray-50/60 hover:bg-brand-50/40">
                    <td className="px-4 py-2.5">
                      <Link href={`/dashboard/systems/${s.id}`} className="font-medium text-ink hover:text-brand-700 hover:underline">
                        {s.name}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge tone={s.kind === "saas" ? "brand" : "neutral"} className="text-[13px]">
                        {s.kind === "saas" ? "SaaS" : "Custom"}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge status={s.status} className="text-[13px]" />
                    </td>
                    <td className="px-4 py-2.5 text-gray-600">{s.owner_name || "Unassigned"}</td>
                    <td className="px-4 py-2.5 text-gray-600">{s.module_count}</td>
                    <td className="px-4 py-2.5 text-gray-600">{s.deployment_count}</td>
                    <td className="px-4 py-2.5">
                      <div className="flex justify-end">
                        <Button variant="info" size="sm" onClick={() => setEditing(s)}>
                          Edit
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {data && rows.length > 0 && (
          <footer className="border-t border-line px-4 py-3 text-[14px] text-muted">
            Showing {rows.length} of {data.count} systems
          </footer>
        )}
      </section>

      {(creating || editing) && (
        <SystemModal
          system={editing}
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
