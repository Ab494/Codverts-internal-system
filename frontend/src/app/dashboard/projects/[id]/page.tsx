"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { fetchProject } from "@/lib/projects-api";
import { fetchMe } from "@/lib/auth";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/cn";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ChangeSystemModal } from "@/components/change-system-modal";
import { StatusBadge } from "@/components/ui/status-badge";
import { CreateInvoiceModal } from "@/components/create-invoice-modal";
import { ProjectRequirements } from "@/components/project-requirements";
import { ProjectTeam } from "@/components/project-team";
import { TechnicalRecordPanel } from "@/components/technical-record-panel";
import { HandoverPanel } from "@/components/handover-panel";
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

function Stat({
  label,
  value,
  hint,
  hintClass,
  children,
}: {
  label: string;
  value: React.ReactNode;
  hint?: string;
  hintClass?: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="min-w-0">
      <div className="text-[13px] text-muted">{label}</div>
      <div className="mt-0.5 truncate text-[17px] font-semibold text-ink">{value}</div>
      {hint && <div className={cn("text-[13px]", hintClass ?? "text-muted")}>{hint}</div>}
      {children}
    </div>
  );
}

function ActionsMenu({
  links,
  onChangeSystem,
}: {
  links: { text: string; href: string }[];
  onChangeSystem: () => void;
}) {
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
            {copied ? "Link copied" : "Copy link to project"}
          </button>
          <button
            type="button"
            className={item}
            onClick={() => {
              setOpen(false);
              onChangeSystem();
            }}
          >
            Change system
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

export default function ProjectDetailPage() {
  const params = useParams();
  const id = Number(params.id);
  const [showInvoice, setShowInvoice] = useState(false);
  const [showSystem, setShowSystem] = useState(false);
  const [tab, setTab] = useState("overview");

  const { data: project, isLoading, isError } = useQuery({
    queryKey: ["project", id],
    queryFn: () => fetchProject(id),
    enabled: !Number.isNaN(id),
  });
  const { data: me } = useQuery({ queryKey: ["me"], queryFn: fetchMe });

  if (isLoading) return <div className="p-6 text-sm text-muted">Loading…</div>;
  if (isError || !project) return <div className="p-6 text-sm text-red-600">Project not found.</div>;

  const links = [
    { text: "Repository", href: project.repository_url },
    { text: "Linear board", href: project.linear_project_url },
    { text: "Production site", href: project.production_url },
  ].filter((l) => l.href);

  const tabs = [
    { key: "overview", label: "Overview" },
    { key: "modules", label: `Modules (${project.module_count ?? 0})` },
    { key: "deployments", label: `Deployments (${project.deployment_count ?? 0})` },
    { key: "phases", label: "Phases" },
    ...(me?.modules.includes("tasks") ? [{ key: "tasks", label: "Tasks" }] : []),
    { key: "team", label: "Team" },
    { key: "requirements", label: "Requirements" },
    ...(me?.modules.includes("technical")
      ? [
          { key: "handover", label: "Handover" },
          { key: "technical", label: "Technical" },
        ]
      : []),
  ];
  const active = tabs.some((t) => t.key === tab) ? tab : "overview";

  const hasTasks = project.task_total !== null && project.task_total !== undefined;
  const total = project.task_total ?? 0;
  const done = project.task_done ?? 0;
  const pct = total > 0 ? Math.round((done / total) * 100) : 0;
  const members = project.project_members.length;
  const due = remaining(project.deadline, project.status);
  const dates =
    project.start_date || project.deadline
      ? `${formatDate(project.start_date)} → ${formatDate(project.deadline)}`
      : "";
  const meta = [project.sales_order_reference, dates].filter(Boolean).join(" · ");

  return (
    <div className="p-4 sm:p-6">
      <Link href="/dashboard/projects" className="text-[14px] text-muted hover:text-ink">
        ← Projects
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
          <ActionsMenu links={links} onChangeSystem={() => setShowSystem(true)} />
        </div>
      </div>

      <div className="mt-5 grid grid-cols-2 gap-x-8 gap-y-4 border-y border-line py-4 sm:grid-cols-3 lg:auto-cols-fr lg:grid-flow-col">
        {hasTasks && (
          <Stat
            label="Task progress"
            value={`${done} / ${total}`}
            hint={total > 0 ? `${pct}% completed` : "No tasks yet"}
          >
            <div className="mt-1.5 h-1 w-full max-w-28 overflow-hidden rounded-full bg-gray-200">
              <div className="h-full rounded-full bg-success" style={{ width: `${pct}%` }} />
            </div>
          </Stat>
        )}
        <Stat label="Team" value={members} hint={members === 1 ? "Member" : "Members"} />
        <Stat label="Project manager" value={project.project_manager_name || "Unassigned"} />
        <Stat
          label="Deadline"
          value={formatDate(project.deadline)}
          hint={due?.text}
          hintClass={due?.late ? "font-medium text-danger" : undefined}
        />
        <Stat label="Start date" value={formatDate(project.start_date)} />
        <Stat label="Sales order" value={project.sales_order_reference || "-"} />
      </div>

      <div role="tablist" className="mt-4 flex gap-6 overflow-x-auto border-b border-line">
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={active === t.key}
            onClick={() => setTab(t.key)}
            className={cn(
              "-mb-px whitespace-nowrap border-b-2 px-1 pb-2.5 pt-1 text-[15px] transition-colors",
              active === t.key
                ? "border-ink font-medium text-ink"
                : "border-transparent text-muted hover:text-ink",
            )}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="mt-5 space-y-6">
        {active === "overview" && (
          <>
            <section className="rounded-card border border-line bg-surface p-5">
              <h2 className="mb-2 text-[15px] font-semibold text-ink">Description</h2>
              <p className="whitespace-pre-wrap text-[15px] text-gray-700">
                {project.description || "No description yet."}
              </p>
            </section>
            {project.technology_names.length > 0 && (
              <section className="rounded-card border border-line bg-surface p-5">
                <h2 className="mb-2 text-[15px] font-semibold text-ink">Technologies</h2>
                <div className="flex flex-wrap gap-1.5">
                  {project.technology_names.map((n) => (
                    <Badge key={n} className="text-[13px]">
                      {n}
                    </Badge>
                  ))}
                </div>
              </section>
            )}
            <section className="rounded-card border border-line bg-surface p-5">
              <h2 className="mb-2 text-[15px] font-semibold text-ink">Links</h2>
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
            </section>
          </>
        )}
        {active === "phases" && <PhasesPanel projectId={id} />}
        {active === "modules" && <ProjectModulesPanel projectId={id} />}
        {active === "deployments" && (
          <ProjectDeploymentsPanel projectId={id} isSaas={project.kind === "saas"} />
        )}
        {active === "tasks" && <ProjectTasks projectId={id} />}
        {active === "team" && <ProjectTeam project={project} />}
        {active === "requirements" && <ProjectRequirements project={project} />}
        {active === "handover" && <HandoverPanel projectId={id} />}
        {active === "technical" && <TechnicalRecordPanel projectId={id} />}
      </div>

      {showInvoice && <CreateInvoiceModal projectId={id} onClose={() => setShowInvoice(false)} />}
      {showSystem && (
        <ChangeSystemModal projectId={id} currentSystemId={project.system} onClose={() => setShowSystem(false)} />
      )}
    </div>
  );
}
