"use client";

import { useState } from "react";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { fetchProject } from "@/lib/projects-api";
import { fetchMe } from "@/lib/auth";
import { CreateInvoiceModal } from "@/components/create-invoice-modal";
import { ProjectRequirements } from "@/components/project-requirements";
import { TechnicalRecordPanel } from "@/components/technical-record-panel";

const STATUS_STYLES: Record<string, string> = {
  planning: "bg-gray-100 text-gray-700",
  active: "bg-green-100 text-green-700",
  on_hold: "bg-yellow-100 text-yellow-700",
  completed: "bg-blue-100 text-blue-700",
  cancelled: "bg-red-100 text-red-700",
};

const PRIORITY_STYLES: Record<string, string> = {
  low: "bg-gray-100 text-gray-700",
  medium: "bg-blue-100 text-blue-700",
  high: "bg-orange-100 text-orange-700",
  critical: "bg-red-100 text-red-700",
};

function label(s: string) {
  return s.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}

function date(s: string | null) {
  if (!s) return "—";
  return new Date(s).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

function Badge({ text, style }: { text: string; style: string }) {
  return <span className={`inline-block rounded-full px-2.5 py-1 text-xs font-medium ${style}`}>{label(text)}</span>;
}

function Field({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <p className="text-xs text-muted">{title}</p>
      <div className="mt-1 text-sm font-medium text-ink">{children}</div>
    </div>
  );
}

export default function ProjectDetailPage() {
  const params = useParams();
  const id = Number(params.id);
  const [showInvoice, setShowInvoice] = useState(false);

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

  return (
    <div className="space-y-6 p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink">{project.name}</h1>
          <p className="mt-1 text-sm text-muted">{project.client_name}</p>
        </div>
        <button
          onClick={() => setShowInvoice(true)}
          className="rounded-control bg-ink px-3 py-2 text-xs font-medium text-white hover:opacity-90"
        >
          Create Invoice
        </button>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <section className="rounded-card border border-line bg-surface p-5">
            <div className="grid grid-cols-2 gap-5 sm:grid-cols-3">
              <Field title="Status">
                <Badge text={project.status} style={STATUS_STYLES[project.status]} />
              </Field>
              <Field title="Priority">
                <Badge text={project.priority} style={PRIORITY_STYLES[project.priority]} />
              </Field>
              <Field title="Project manager">{project.project_manager_name || "Unassigned"}</Field>
              <Field title="Sales order">{project.sales_order_reference || "—"}</Field>
              <Field title="Start date">{date(project.start_date)}</Field>
              <Field title="Deadline">{date(project.deadline)}</Field>
            </div>
          </section>

          <ProjectRequirements project={project} />

          {me?.modules.includes("technical") && <TechnicalRecordPanel projectId={id} />}
        </div>

        <div className="space-y-6">
          <section className="rounded-card border border-line bg-surface p-5">
            <h2 className="mb-3 text-sm font-semibold text-ink">Links</h2>
            {links.length === 0 ? (
              <p className="text-sm text-muted">No links added yet.</p>
            ) : (
              <ul className="space-y-2">
                {links.map((l) => (
                  <li key={l.text}>
                    <a
                      href={l.href}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="flex items-center gap-2 text-sm text-blue-600 hover:underline"
                    >
                      {l.text}
                      <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="rounded-card border border-line bg-surface p-5">
            <h2 className="mb-3 text-sm font-semibold text-ink">Team</h2>
            {project.project_members.length === 0 ? (
              <p className="text-sm text-muted">No members assigned yet.</p>
            ) : (
              <ul className="divide-y divide-line">
                {project.project_members.map((m) => (
                  <li key={m.id} className="flex items-center justify-between gap-3 py-2 text-sm">
                    <span className="font-medium text-ink">{m.user_name}</span>
                    <span className="text-muted">{label(m.role)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>

      {showInvoice && <CreateInvoiceModal projectId={id} onClose={() => setShowInvoice(false)} />}
    </div>
  );
}
