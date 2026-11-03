"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink, Plus } from "lucide-react";
import {
  fetchSystem,
  fetchSystemDeployments,
  fetchSystemModules,
  fetchSystemProjects,
} from "@/lib/systems-api";
import { formatDate, formatMoney } from "@/lib/format";
import { cn } from "@/lib/cn";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DeploymentModal } from "@/components/deployment-modal";
import { ModuleModal } from "@/components/module-modal";
import type { Deployment, SystemModule } from "@/lib/types";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";

type Tab = "modules" | "deployments" | "projects";

function Stat({ label, value, hint }: { label: string; value: React.ReactNode; hint?: string }) {
  return (
    <div className="min-w-0">
      <div className="text-[13px] text-muted">{label}</div>
      <div className="mt-0.5 truncate text-[17px] font-semibold text-ink">{value}</div>
      {hint && <div className="text-[13px] text-muted">{hint}</div>}
    </div>
  );
}

const TABLE = "overflow-x-auto rounded-card border border-line bg-surface shadow-card";
const TH = "whitespace-nowrap px-4 py-3 font-medium";
const TD = "px-4 py-2.5";

function ListState({
  isLoading,
  isError,
  empty,
  emptyTitle,
  emptyHint,
  children,
}: {
  isLoading: boolean;
  isError: boolean;
  empty: boolean;
  emptyTitle: string;
  emptyHint: string;
  children: React.ReactNode;
}) {
  if (isError) return <p className="text-[15px] text-red-600">Failed to load.</p>;
  if (isLoading) return <Skeleton className="h-24 w-full" />;
  if (empty) return <EmptyState title={emptyTitle} description={emptyHint} />;
  return <>{children}</>;
}

export default function SystemDetailPage() {
  const params = useParams();
  const id = Number(params.id);
  const enabled = !Number.isNaN(id);
  const [tab, setTab] = useState<Tab>("modules");
  const [moduleForm, setModuleForm] = useState<SystemModule | "new" | null>(null);
  const [deploymentForm, setDeploymentForm] = useState<Deployment | "new" | null>(null);

  const system = useQuery({ queryKey: ["system", id], queryFn: () => fetchSystem(id), enabled });
  const modules = useQuery({ queryKey: ["system-modules", id], queryFn: () => fetchSystemModules(id), enabled });
  const deployments = useQuery({
    queryKey: ["system-deployments", id],
    queryFn: () => fetchSystemDeployments(id),
    enabled,
  });
  const projects = useQuery({ queryKey: ["system-projects", id], queryFn: () => fetchSystemProjects(id), enabled });

  if (system.isLoading) return <div className="p-6 text-sm text-muted">Loading…</div>;
  if (system.isError || !system.data) return <div className="p-6 text-sm text-red-600">System not found.</div>;

  const s = system.data;
  const mods = modules.data?.results ?? [];
  const deps = deployments.data?.results ?? [];
  const projs = projects.data?.results ?? [];
  const isSaas = s.kind === "saas";
  const activeDeps = deps.filter((d) => d.status === "active");
  const paying = activeDeps.filter((d) => d.monthly_price);
  const mrr = paying.reduce((sum, d) => sum + Number(d.monthly_price), 0);

  const tabs: { key: Tab; label: string; count: number }[] = [
    { key: "modules", label: "Modules", count: modules.data?.count ?? 0 },
    { key: "deployments", label: "Deployments", count: deployments.data?.count ?? 0 },
    { key: "projects", label: "Projects", count: projects.data?.count ?? 0 },
  ];

  return (
    <div className="p-4 sm:p-6">
      <Link href="/dashboard/systems" className="text-[14px] text-muted hover:text-ink">
        ← Systems
      </Link>

      <div className="mt-2 min-w-0">
        <h1 className="text-[26px] font-semibold leading-tight text-ink">{s.name}</h1>
        {s.description && <p className="mt-0.5 max-w-3xl text-[15px] text-gray-600">{s.description}</p>}
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <StatusBadge status={s.status} className="px-3 py-1 text-[14px]" />
          <Badge tone={isSaas ? "brand" : "neutral"} className="text-[13px]">
            {isSaas ? "SaaS" : "Custom"}
          </Badge>
          {s.repository_url && (
            <a
              href={s.repository_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-[14px] text-info hover:underline"
            >
              Repository
              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            </a>
          )}
        </div>
      </div>

      <div className="mt-5 grid grid-cols-2 gap-x-8 gap-y-4 border-y border-line py-4 sm:grid-cols-3 lg:auto-cols-fr lg:grid-flow-col">
        <Stat label="Owner" value={s.owner_name || "Unassigned"} />
        <Stat label="Modules" value={modules.data?.count ?? 0} />
        <Stat
          label="Deployments"
          value={deployments.data?.count ?? 0}
          hint={deps.length ? `${activeDeps.length} active` : undefined}
        />
        <Stat label="Projects" value={projects.data?.count ?? 0} />
        {isSaas && (
          <Stat
            label="Monthly recurring"
            value={formatMoney(mrr)}
            hint={paying.length ? `${paying.length} paying` : "No paying deployments"}
          />
        )}
      </div>

      {moduleForm && (
        <ModuleModal
          systemId={id}
          item={moduleForm === "new" ? null : moduleForm}
          onClose={() => setModuleForm(null)}
        />
      )}
      {deploymentForm && (
        <DeploymentModal
          systemId={id}
          isSaas={isSaas}
          item={deploymentForm === "new" ? null : deploymentForm}
          onClose={() => setDeploymentForm(null)}
        />
      )}

      <div role="tablist" className="mt-4 flex gap-6 overflow-x-auto border-b border-line">
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={tab === t.key}
            onClick={() => setTab(t.key)}
            className={cn(
              "-mb-px whitespace-nowrap border-b-2 px-1 pb-2.5 pt-1 text-[15px] transition-colors",
              tab === t.key ? "border-ink font-medium text-ink" : "border-transparent text-muted hover:text-ink",
            )}
          >
            {t.label} <span className="text-muted">({t.count})</span>
          </button>
        ))}
      </div>

      <div className="mt-5">
        {tab !== "projects" && (
          <div className="mb-3 flex justify-end">
            <Button onClick={() => (tab === "modules" ? setModuleForm("new") : setDeploymentForm("new"))}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              {tab === "modules" ? "Add module" : "Add deployment"}
            </Button>
          </div>
        )}
        {tab === "modules" && (
          <ListState
            isLoading={modules.isLoading}
            isError={modules.isError}
            empty={mods.length === 0}
            emptyTitle="No modules yet"
            emptyHint="Modules are the functional pieces of this system, such as POS, Inventory or SMS."
          >
            <div className={TABLE}>
              <table className="w-full text-left text-[15px]">
                <thead className="border-b border-line bg-gray-50 text-gray-600">
                  <tr>
                    <th className={TH}>Module</th>
                    <th className={TH}>Description</th>
                    <th className={TH}>Status</th>
                    <th className={TH}>Owner</th>
                    <th className={cn(TH, "text-right")}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {mods.map((m) => (
                    <tr key={m.id} className="border-b border-line last:border-0 even:bg-gray-50/60">
                      <td className={cn(TD, "font-medium text-ink")}>{m.name}</td>
                      <td className={cn(TD, "max-w-md truncate text-gray-600")}>{m.description || "-"}</td>
                      <td className={TD}>
                        <StatusBadge status={m.status} className="text-[13px]" />
                      </td>
                      <td className={cn(TD, "text-gray-600")}>{m.owner_name || "Unassigned"}</td>
                      <td className={TD}>
                        <div className="flex justify-end">
                          <Button variant="info" size="sm" onClick={() => setModuleForm(m)}>
                            Edit
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </ListState>
        )}

        {tab === "deployments" && (
          <ListState
            isLoading={deployments.isLoading}
            isError={deployments.isError}
            empty={deps.length === 0}
            emptyTitle="No deployments yet"
            emptyHint="A deployment is one client running this system, with its address and server."
          >
            <div className={TABLE}>
              <table className="w-full text-left text-[15px]">
                <thead className="border-b border-line bg-gray-50 text-gray-600">
                  <tr>
                    <th className={TH}>Client</th>
                    <th className={TH}>Address</th>
                    <th className={TH}>Host</th>
                    <th className={TH}>Status</th>
                    <th className={TH}>Started</th>
                    {isSaas && <th className={TH}>Plan</th>}
                    {isSaas && <th className={TH}>Monthly price</th>}
                    <th className={cn(TH, "text-right")}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {deps.map((d) => (
                    <tr key={d.id} className="border-b border-line last:border-0 even:bg-gray-50/60">
                      <td className={cn(TD, "font-medium text-ink")}>{d.client_name}</td>
                      <td className={TD}>
                        {d.environment_url ? (
                          <a
                            href={d.environment_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-info hover:underline"
                          >
                            {d.environment_url.replace(/^https?:\/\//, "")}
                          </a>
                        ) : (
                          "-"
                        )}
                      </td>
                      <td className={cn(TD, "text-gray-600")}>{d.host || "-"}</td>
                      <td className={TD}>
                        <StatusBadge status={d.status} className="text-[13px]" />
                      </td>
                      <td className={cn(TD, "whitespace-nowrap text-gray-600")}>{formatDate(d.started_on)}</td>
                      {isSaas && <td className={cn(TD, "text-gray-600")}>{d.plan || "-"}</td>}
                      {isSaas && (
                        <td className={cn(TD, "whitespace-nowrap text-gray-600")}>
                          {d.monthly_price ? formatMoney(d.monthly_price) : "-"}
                        </td>
                      )}
                      <td className={TD}>
                        <div className="flex justify-end">
                          <Button variant="info" size="sm" onClick={() => setDeploymentForm(d)}>
                            Edit
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </ListState>
        )}

        {tab === "projects" && (
          <ListState
            isLoading={projects.isLoading}
            isError={projects.isError}
            empty={projs.length === 0}
            emptyTitle="No projects on this system yet"
            emptyHint="Link a project from its page (••• then Change system), or pick this system when creating one."
          >
            <div className={TABLE}>
              <table className="w-full text-left text-[15px]">
                <thead className="border-b border-line bg-gray-50 text-gray-600">
                  <tr>
                    <th className={TH}>Project</th>
                    <th className={TH}>Client</th>
                    <th className={TH}>Status</th>
                    <th className={TH}>Project manager</th>
                    <th className={TH}>Deadline</th>
                  </tr>
                </thead>
                <tbody>
                  {projs.map((p) => (
                    <tr key={p.id} className="border-b border-line last:border-0 even:bg-gray-50/60">
                      <td className={TD}>
                        <Link
                          href={`/dashboard/projects/${p.id}`}
                          className="font-medium text-ink hover:text-brand-700 hover:underline"
                        >
                          {p.name}
                        </Link>
                      </td>
                      <td className={cn(TD, "text-gray-600")}>{p.client_name}</td>
                      <td className={TD}>
                        <StatusBadge status={p.status} className="text-[13px]" />
                      </td>
                      <td className={cn(TD, "text-gray-600")}>{p.project_manager_name || "Unassigned"}</td>
                      <td className={cn(TD, "whitespace-nowrap text-gray-600")}>{formatDate(p.deadline)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </ListState>
        )}
      </div>
    </div>
  );
}
