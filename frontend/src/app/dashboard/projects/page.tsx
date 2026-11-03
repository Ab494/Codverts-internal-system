"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { fetchProjects } from "@/lib/projects-api";
import { formatDate } from "@/lib/format";
import { NewProjectModal } from "@/components/new-project-modal";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";

export default function ProjectsPage() {
  const [showNew, setShowNew] = useState(false);
  const [search, setSearch] = useState("");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["projects", search],
    queryFn: () => fetchProjects(search || undefined),
  });

  const rows = data?.results ?? [];

  return (
    <div className="p-4 sm:p-6">
      <section className="overflow-hidden rounded-card border border-line bg-surface shadow-card">
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <div>
            <h1 className="text-[19px] font-semibold text-ink">Projects register</h1>
            <p className="text-[14px] text-muted">Every project, the system it works on and where it stands.</p>
          </div>
          <Button onClick={() => setShowNew(true)}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            New project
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
              placeholder="Search projects…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-64 pl-9"
            />
          </div>
        </div>

        {isError ? (
          <p className="px-4 pb-4 text-[15px] text-red-600">Failed to load projects.</p>
        ) : isLoading ? (
          <div className="space-y-2 px-4 pb-4">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-8 w-full" />
            ))}
          </div>
        ) : rows.length === 0 ? (
          <div className="px-4 pb-4">
            <EmptyState title="No projects found" description={search ? "Try a different search." : undefined} />
          </div>
        ) : (
          <div className="overflow-x-auto border-t border-line">
            <table className="w-full text-left text-[15px]">
              <thead className="border-b border-line bg-gray-50 text-gray-600">
                <tr>
                  {["Name", "Client", "System", "Status", "Priority", "Project manager", "Deadline"].map((h) => (
                    <th key={h} className="whitespace-nowrap px-4 py-3 font-medium">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((p) => (
                  <tr key={p.id} className="border-b border-line last:border-0 even:bg-gray-50/60 hover:bg-brand-50/40">
                    <td className="px-4 py-2.5">
                      <Link
                        href={`/dashboard/projects/${p.id}`}
                        className="font-medium text-ink hover:text-brand-700 hover:underline"
                      >
                        {p.name}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5 text-gray-600">{p.client_name}</td>
                    <td className="px-4 py-2.5 text-gray-600">
                      {p.system_name || <span className="text-gray-400">No system</span>}
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge status={p.status} className="text-[13px]" />
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge status={p.priority} className="text-[13px]" />
                    </td>
                    <td className="px-4 py-2.5 text-gray-600">{p.project_manager_name || "Unassigned"}</td>
                    <td className="whitespace-nowrap px-4 py-2.5 text-gray-600">{formatDate(p.deadline)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {data && rows.length > 0 && (
          <footer className="border-t border-line px-4 py-3 text-[14px] text-muted">
            Showing {rows.length} of {data.count} projects
          </footer>
        )}
      </section>

      {showNew && <NewProjectModal onClose={() => setShowNew(false)} />}
    </div>
  );
}
