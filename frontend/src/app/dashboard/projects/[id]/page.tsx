"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Boxes, CalendarClock, ExternalLink, ListChecks, Server, UserCheck, Users } from "lucide-react";
import { fetchProject } from "@/lib/projects-api";
import { fetchMe } from "@/lib/auth";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/cn";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { StatTile } from "@/components/ui/stat-tile";
import { StatusBadge } from "@/components/ui/status-badge";
import { CreateInvoiceModal } from "@/components/create-invoice-modal";
import { ProjectRequirements } from "@/components/project-requirements";
import { ProjectTeam } from "@/components/project-team";
import { AccessPanel } from "@/components/handover-panel";
import { fetchHandover } from "@/lib/handover-api";
import { ProjectTasks } from "@/components/project-tasks";
import { PhasesPanel } from "@/components/phases-panel";
import { ProjectModulesPanel } from "@/components/project-modules-panel";
import { ProjectDeploymentsPanel } from "@/components/project-deployments-panel";

const PRIORITY_TONE = {
  low: "neutral",
  medium: "info",
  high: "warning",
  critical: "danger",
} as const;

const H2 = "mb-3 text-[17px] font-semibold text-ink";

function cap(s: string) {
  return s.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}

function remaining(deadline: string | null, status: string): { text: string; late: boolean } | null {
  if (!deadline) return null;
  if (status === "completed") return { text: "Completed", late: false };
  if (status === "cancelled") return null;
  const due = new Date(`${deadline}T00:00:00`);
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const days = Math.round((due.getTime() - today.getTime()) / 86400000);
  if (days > 0) return { text: `${days} day${days === 1 ? "" : "s"} remaining`, late: false };
  if (days === 0) return { text: "Due today", late: false };
  return { text: `${-days} day${days === -1 ? "" : "s"} overdue`, late: true };
}

function Detail({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 py-2.5 text-[15px]">
      <dt className="text-muted">{label}</dt>
      <dd className="text-right font-medium text-ink">{children}</dd>
    </div>
  );
}

function ActionsMenu({ links }: { links: { text: string; href: string }[] }) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function onDown(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, []);

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard may be blocked */
    }
  }

  const item = "flex w-full items-center gap-2 rounded-control px-3 py-2 text-left text-[15px] text-gray-700 hover:bg-gray-100";

  return (
    <div className="relative" ref={ref}>
      <Button variant="secondary" aria-label="More actions" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
        •••
      </Button>
      {open && (
        <div className="absolute right-0 z-20 mt-2 w-56 rounded-card border border-line bg-surface p-1 shadow-lg">
          <button type="button" className={item} onClick={copyLink}>
            {copied ? "Link copied" : "Copy link"}
          </button>
          {links.length > 0 && <div className="my-1 border-t border-line" />}
          {links.map((l) => (
            <a key={l.text} href={l.href} target="_blank" rel="noopener noreferrer" className={item}>
              {l.text}
              <ExternalLink className="ml-auto h-3.5 w-3.5 text-gray-400" aria-hidden="true" />
            </a>
          ))}
        </div>
      )}
    </div>
  );
}

export default function SystemDetailPage() {
  const params = useParams();
  const id = Number(params.id);
  const [showInvoice, setShowInvoice] = useState(false);
  const [tab, setTab] = useState("overview");

  const { data: project, isLoading, isError } = useQuery({
    queryKey: ["project", id],
    queryFn: () => fetchProject(id),
    enabled: !Number.isNaN(id),
  });
  const { data: me } = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const { data: myHandover } = useQuery({
    queryKey: ["project-handover", id],
    queryFn: () => fetchHandover(id),
    enabled: !!me && !me.modules.includes("technical") && !Number.isNaN(id),
    retry: false,
  });

  if (isLoading) return <div className="p-6 text-sm text-muted">Loading…</div>;
  if (isError || !project) return <div className="p-6 text-sm text-red-600">System not found.</div>;

  const links = [
    { text: "Repository", href: project.repository_url },
    { text: "Linear board", href: project.linear_project_url },
    { text: "Production site", href: project.production_url },
  ].filter((l) => l.href);

  const canTasks = !!me?.modules.includes("tasks");
  const meId = (me as { id?: number } | undefined)?.id;
  const isReceiver =
    !!myHandover &&
    meId !== undefined &&
    myHandover.received_by === meId &&
    (myHandover.status === "handed_over" || myHandover.status === "accepted");
  const canTech = !!me?.modules.includes("technical") || isReceiver;
  const tabs = [
    { key: "overview", label: "Overview" },
    { key: "modules", label: `Modules (${project.module_count ?? 0})` },
    { key: "deployments", label: `Deployments (${project.deployment_count ?? 0})` },
    { key: "phases", label: "Phases" },
    ...(canTasks ? [{ key: "tasks", label: "Tasks" }] : []),
    { key: "team", label: "Team" },
    ...(canTech ? [{ key: "access", label: "Technical details" }] : []),
  ];
  const active = tabs.some((t) => t.key === tab) ? tab : "overview";

  const hasTasks = project.task_total !== null && project.task_total !== undefined;
  const total = project.task_total ?? 0;
  const done = project.task_done ?? 0;
  const pct = total > 0 ? Math.round((done / total) * 100) : 0;
  const members = project.project_members.length;
  const due = remaining(project.deadline, project.status);
  const dates =
    project.start_date || project.deadline ? `${formatDate(project.start_date)} → ${formatDate(project.deadline)}` : "";
  const meta = [project.sales_order_reference, dates].filter(Boolean).join(" · ");

  return (
    <div className="p-4 sm:p-6">
      <Link href="/dashboard/projects" className="text-[14px] text-muted hover:text-ink">
        ← Systems
      </Link>

      <div className="mt-2 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-[26px] font-semibold leading-tight text-ink">{project.name}</h1>
          <p className="mt-0.5 text-[16px] text-gray-600">
            {project.client_name || (project.kind === "saas" ? "SaaS platform" : "No client")}
            {project.based_on_name && (
              <span className="text-muted">
                {" · based on "}
                <Link href={`/dashboard/projects/${project.based_on}`} className="hover:text-ink hover:underline">
                  {project.based_on_name}
                </Link>
              </span>
            )}
          </p>
          {meta && <p className="mt-1 text-[14px] text-muted">{meta}</p>}
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <StatusBadge status={project.status} className="px-3 py-1 text-[14px]" />
            <Badge tone={project.kind === "saas" ? "brand" : "neutral"} className="text-[13px]">
              {project.kind === "saas" ? "SaaS" : "Custom"}
            </Badge>
            <Badge tone={PRIORITY_TONE[project.priority as keyof typeof PRIORITY_TONE] ?? "neutral"} className="text-[13px]">
              {cap(project.priority)} priority
            </Badge>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="danger" onClick={() => setShowInvoice(true)}>
            Create Invoice
          </Button>
          <ActionsMenu links={links} />
        </div>
      </div>

      <div className="mt-5 grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        {hasTasks && (
          <StatTile
            icon={ListChecks}
            color="green"
            label="Task progress"
            value={`${done} / ${total}`}
            hint={total > 0 ? `${pct}% completed` : "No tasks yet"}
            progress={total > 0 ? pct : undefined}
            onClick={canTasks ? () => setTab("tasks") : undefined}
          />
        )}
        <StatTile
          icon={Users}
          color="teal"
          label="Team"
          value={members}
          hint={members === 1 ? "Member" : "Members"}
          onClick={() => setTab("team")}
        />
        <StatTile
          icon={UserCheck}
          color="blue"
          label="Project manager"
          value={project.project_manager_name || "Unassigned"}
          compact
        />
        <StatTile
          icon={CalendarClock}
          color={due?.late ? "red" : "orange"}
          label="Deadline"
          value={formatDate(project.deadline)}
          hint={due?.text}
          compact
        />
        <StatTile
          icon={Boxes}
          color="purple"
          label="Modules"
          value={project.module_count ?? 0}
          onClick={() => setTab("modules")}
        />
        <StatTile
          icon={Server}
          color="navy"
          label="Deployments"
          value={project.deployment_count ?? 0}
          hint={project.kind === "saas" ? "Subscribers" : "Installations"}
          onClick={() => setTab("deployments")}
        />
      </div>

      <div role="tablist" className="mt-6 flex gap-6 overflow-x-auto border-b border-line">
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={active === t.key}
            onClick={() => setTab(t.key)}
            className={cn(
              "-mb-px whitespace-nowrap border-b-2 px-1 pb-2.5 pt-1 text-[15px] transition-colors",
              active === t.key ? "border-danger font-medium text-ink" : "border-transparent text-muted hover:text-ink",
            )}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="mt-5">
        {active === "overview" && (
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-6 lg:col-span-2">
              <Card>
                <h2 className={H2}>Description</h2>
                <p className="whitespace-pre-wrap text-[15px] text-gray-700">
                  {project.description || "No description yet."}
                </p>
              </Card>
              <ProjectRequirements project={project} />
            </div>
            <div className="space-y-6">
              <Card>
                <h2 className={H2}>Details</h2>
                <dl className="divide-y divide-line">
                  <Detail label="Type">{project.kind === "saas" ? "SaaS platform" : "Custom system"}</Detail>
                  <Detail label="Client">{project.client_name || "-"}</Detail>
                  <Detail label="Sales order">{project.sales_order_reference || "None linked"}</Detail>
                  <Detail label="Start date">{formatDate(project.start_date)}</Detail>
                  <Detail label="Deadline">{formatDate(project.deadline)}</Detail>
                </dl>
              </Card>
              <Card>
                <h2 className={H2}>Links</h2>
                {links.length === 0 ? (
                  <p className="text-[15px] text-muted">No links added yet.</p>
                ) : (
                  <ul className="space-y-2">
                    {links.map((l) => (
                      <li key={l.text}>
                        <a
                          href={l.href}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-2 text-[15px] text-info hover:underline"
                        >
                          {l.text}
                          <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                        </a>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </div>
          </div>
        )}
        {active === "modules" && <ProjectModulesPanel projectId={id} />}
        {active === "deployments" && <ProjectDeploymentsPanel projectId={id} isSaas={project.kind === "saas"} />}
        {active === "phases" && <PhasesPanel projectId={id} />}
        {active === "tasks" && <ProjectTasks projectId={id} />}
        {active === "team" && <ProjectTeam project={project} />}
        {active === "access" && <AccessPanel projectId={id} />}
      </div>

      {showInvoice && <CreateInvoiceModal projectId={id} onClose={() => setShowInvoice(false)} />}
    </div>
  );
}
