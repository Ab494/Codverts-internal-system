"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { fetchClients } from "@/lib/clients-api";
import { formatDate } from "@/lib/format";
import { buttonClass } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";

export default function ClientsPage() {
  const [search, setSearch] = useState("");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["clients", search],
    queryFn: () => fetchClients(search || undefined),
  });

  const rows = data?.results ?? [];

  return (
    <div className="p-4 sm:p-6">
      <section className="overflow-hidden rounded-card border border-line bg-surface shadow-card">
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <div>
            <h1 className="text-[19px] font-semibold text-ink">Clients register</h1>
            <p className="text-[14px] text-muted">Every client, their status and who looks after them.</p>
          </div>
          <Link href="/dashboard/clients/new" className={buttonClass("primary")}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            New client
          </Link>
        </header>

        <div className="flex items-center justify-end px-4 py-3">
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400"
              aria-hidden="true"
            />
            <Input
              type="search"
              placeholder="Search clients…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-64 pl-9"
            />
          </div>
        </div>

        {isError ? (
          <p className="px-4 pb-4 text-[15px] text-red-600">Failed to load clients.</p>
        ) : isLoading ? (
          <div className="space-y-2 px-4 pb-4">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-8 w-full" />
            ))}
          </div>
        ) : rows.length === 0 ? (
          <div className="px-4 pb-4">
            <EmptyState title="No clients found" description={search ? "Try a different search." : undefined} />
          </div>
        ) : (
          <div className="overflow-x-auto border-t border-line">
            <table className="w-full text-left text-[15px]">
              <thead className="border-b border-line bg-gray-50 text-gray-600">
                <tr>
                  <th className="whitespace-nowrap px-4 py-3 font-medium">Name</th>
                  <th className="whitespace-nowrap px-4 py-3 font-medium">Status</th>
                  <th className="whitespace-nowrap px-4 py-3 font-medium">Industry</th>
                  <th className="whitespace-nowrap px-4 py-3 font-medium">Account manager</th>
                  <th className="whitespace-nowrap px-4 py-3 font-medium">Updated</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((client) => (
                  <tr key={client.id} className="border-b border-line last:border-0 even:bg-gray-50/60 hover:bg-brand-50/40">
                    <td className="px-4 py-2.5">
                      <Link href={`/dashboard/clients/${client.id}`} className="font-medium text-ink hover:text-brand-700 hover:underline">
                        {client.name}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge status={client.status} className="text-[13px]" />
                    </td>
                    <td className="px-4 py-2.5 text-gray-600">{client.industry || "-"}</td>
                    <td className="px-4 py-2.5 text-gray-600">{client.account_manager_name || "Unassigned"}</td>
                    <td className="whitespace-nowrap px-4 py-2.5 text-gray-600">{formatDate(client.updated_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {data && rows.length > 0 && (
          <footer className="border-t border-line px-4 py-3 text-[14px] text-muted">
            Showing {rows.length} of {data.count} clients
          </footer>
        )}
      </section>
    </div>
  );
}
