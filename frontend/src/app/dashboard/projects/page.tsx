"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Activity, Boxes, CalendarClock, Cloud, Eye, Plus, Search } from "lucide-react";
import { fetchProjects, fetchProjectsSummary } from "@/lib/projects-api";
import { formatDate } from "@/lib/format";
import { NewProjectModal } from "@/components/new-project-modal";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Input, Select } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { StatTile } from "@/components/ui/stat-tile";

const HEADERS = [
  "Name",
  "Type",
  "Client",
  "Status",
  "Priority",
  "Project manager",
  "Deadline",
  "Modules",
  "Deployments",
  "Actions",
];

export default function SystemsPage() {
  const [showNew, setShowNew] = useState(false);
  const [search, setSearch] = useState("");
  const [kind, setKind] = useState("");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["projects", search, kind],
    queryFn: () => fetchProjects(search || undefined, kind ? { kind } : undefined),
  });

  const { data: summary } = useQuery({
    queryKey: ["projects", "summary"],
    queryFn: fetchProjectsSummary,
  });

  const rows = data?.results ?? [];

  return (
    <div className="p-4 sm:p-6">
      <div className="mb-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatTile icon={Boxes} color="teal" label="Systems" value={summary?.total ?? "-"} hint="In the register" />
        <StatTile icon={Activity} color="green" label="Active" value={summary?.active ?? "-"} hint="Being built or run" />
        <StatTile
          icon={Cloud}
          color="purple"
          label="Custom / SaaS"
          value={summary ? `${summary.custom} / ${summary.saas}` : "-"}
          hint="By type"
        />
        <StatTile
          icon={CalendarClock}
          color="red"
          label="Overdue"
          value={summary?.overdue ?? "-"}
          hint="Past deadline, not finished"
        />
      </div>
      <section className="overflow-hidden rounded-card border border-line bg-surface shadow-card">
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <div>
            <h1 className="text-[19px] font-semibold text-ink">Systems register</h1>
            <p className="text-[14px] text-muted">
              Everything Codverts builds: custom systems for clients and our own SaaS platforms.
            </p>
          </div>
          <Button onClick={() => setShowNew(true)}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            New system
          </Button>
        </header>

        <div className="flex flex-wrap items-center justify-end gap-3 px-4 py-3">
          <Select value={kind} onChange={(e) => setKind(e.target.value)} className="w-44">
            <option value="">All types</option>
            <option value="custom">Custom</option>
            <option value="saas">SaaS</option>
          </Select>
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
              title={search || kind ? "No systems found" : "No systems yet"}
              description={search || kind ? "Try a different search or type." : "Add the first one with New system."}
            />
          </div>
        ) : (
          <div className="overflow-x-auto border-t border-line">
            <table className="w-full text-left text-[15px]">
              <thead className="border-b border-line bg-gray-50 text-gray-600">
                <tr>
                  {HEADERS.map((h) => (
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
                      <span className="font-medium text-ink">{p.name}</span>
                      {p.based_on_name && (
                        <div className="text-[13px] text-muted">based on {p.based_on_name}</div>
                      )}
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge tone={p.kind === "saas" ? "brand" : "neutral"} className="text-[13px]">
                        {p.kind === "saas" ? "SaaS" : "Custom"}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-gray-600">
                      {p.client_name || (p.kind === "saas" ? "SaaS platform" : "-")}
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge status={p.status} className="text-[13px]" />
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge status={p.priority} className="text-[13px]" />
                    </td>
                    <td className="px-4 py-2.5 text-gray-600">{p.project_manager_name || "Unassigned"}</td>
                    <td className="whitespace-nowrap px-4 py-2.5 text-gray-600">{formatDate(p.deadline)}</td>
                    <td className="px-4 py-2.5 text-gray-600">{p.module_count}</td>
                    <td className="px-4 py-2.5 text-gray-600">{p.deployment_count}</td>
                    <td className="px-4 py-2.5">
                      <Link
                        href={`/dashboard/projects/${p.id}`}
                        aria-label={`View ${p.name}`}
                        className="inline-flex items-center gap-2 whitespace-nowrap rounded-control border border-brand-200 bg-brand-50 px-3 py-1.5 text-[13px] font-medium text-brand-700 transition-colors hover:border-brand-300 hover:bg-brand-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-2"
                      >
                        <Eye className="h-4 w-4" aria-hidden="true" />
                        View
                      </Link>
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

      {showNew && <NewProjectModal onClose={() => setShowNew(false)} />}
    </div>
  );
}
