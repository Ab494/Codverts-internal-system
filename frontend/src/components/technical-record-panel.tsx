"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Modal } from "@/components/ui/modal";
import { Button } from "@/components/ui/button";
import { Code, Cloud, Database, Download, ExternalLink, Eye, EyeOff, FileText, Globe, Pencil } from "lucide-react";
import {
  apiErrorText,
  fetchTechnicalRecord,
  saveTechnicalRecord,
  type TechnicalRecordInput,
} from "@/lib/projects-api";

type FieldType = "text" | "url" | "textarea" | "select";

interface FieldDef {
  key: string;
  label: string;
  type?: FieldType;
  wide?: boolean;
}

const DEPLOYMENT_OPTIONS: Record<string, string> = {
  git_pull: "Git pull on server",
  rsync: "Rsync",
  ci_cd: "CI/CD pipeline",
  docker: "Docker",
  manual: "Manual upload",
  other: "Other",
};

const FIELDS: FieldDef[] = [
  { key: "domain_name", label: "Domain" },
  { key: "application_url", label: "Application URL", type: "url" },
  { key: "staging_url", label: "Staging URL", type: "url" },
  { key: "hosting_provider", label: "Hosting provider" },
  { key: "hosting_panel", label: "Hosting panel" },
  { key: "server_name", label: "Server name" },
  { key: "server_ip", label: "Server IP" },
  { key: "database", label: "Database" },
  { key: "technology_stack", label: "Technology stack", wide: true },
  { key: "deployment_method", label: "Deployment method", type: "select" },
  { key: "documentation_url", label: "Documentation link", type: "url" },
  { key: "documentation", label: "Technical documentation", type: "textarea", wide: true },
  { key: "credentials_reference", label: "Credentials reference", wide: true },
];

const INPUT = "mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm";

function valueOf(record: unknown, key: string) {
  const v = (record as Record<string, unknown> | null)?.[key];
  return v === null || v === undefined ? "" : String(v);
}

function InfoCard({
  icon: Icon,
  title,
  children,
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="flex h-full flex-col overflow-hidden rounded-card border border-line">
      <h3 className="flex items-center gap-2 border-b border-line bg-gray-50 px-4 py-2.5 text-[0.9rem] font-semibold text-ink">
        <Icon className="h-4 w-4" />
        {title}
      </h3>
      <dl className="flex-1 divide-y divide-line px-4">{children}</dl>
    </section>
  );
}

function InfoRow({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="-mx-4 flex items-start justify-between gap-4 px-4 py-2 text-[0.9rem] transition-colors hover:bg-gray-50">
      <dt className="text-muted">{label}</dt>
      <dd className="break-words text-right font-medium text-ink">{children}</dd>
    </div>
  );
}

function ExtLink({ href, text }: { href: string; text: string }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-info hover:underline">
      {text}
      <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
    </a>
  );
}

function downloadText(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

export function TechnicalRecordPanel({
  projectId,
  embedded = false,
  readOnly = false,
}: {
  projectId: number;
  embedded?: boolean;
  readOnly?: boolean;
}) {
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [showDoc, setShowDoc] = useState(false);
  const [form, setForm] = useState<Record<string, string>>({});

  const { data: record, isLoading, isError } = useQuery({
    queryKey: ["project-technical", projectId],
    queryFn: () => fetchTechnicalRecord(projectId),
    retry: false,
  });

  const save = useMutation({
    mutationFn: () => {
      const payload: TechnicalRecordInput = { ...form };
      if (!payload.server_ip) payload.server_ip = null;
      return saveTechnicalRecord(projectId, record?.id ?? null, payload);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["project-technical", projectId] });
      setEditing(false);
    },
  });

  function startEdit() {
    setForm(Object.fromEntries(FIELDS.map((f) => [f.key, valueOf(record, f.key)])));
    setEditing(true);
  }

  return (
    <div className={embedded ? "text-sm" : "rounded-card border border-line bg-surface p-5 text-sm"}>
      <div className="mb-4 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-card bg-gray-100 text-ink">
            <Code className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-ink">Technical details</h2>
            <p className="text-[0.85rem] text-muted">System configuration and access information</p>
          </div>
        </div>
        {!editing && !isLoading && !isError && !readOnly && (
          <Button variant="info" onClick={startEdit}>
            <Pencil className="h-4 w-4" aria-hidden="true" />
            {record ? "Edit" : "Add details"}
          </Button>
        )}
      </div>

      {isLoading && <p className="text-gray-400">Loading…</p>}
      {isError && <p className="text-red-600">Could not load technical details.</p>}

      {!isLoading && !isError && !editing && !record && (
        <p className="text-gray-400">No technical details recorded yet.</p>
      )}

      {!isLoading && !isError && !editing && record && (() => {
        const v = (k: string) => valueOf(record, k);
        const dash = (k: string) => v(k) || "-";
        const doc = v("documentation");
        return (
          <div className="space-y-4">
            <div className="grid gap-4 md:grid-cols-2">
              <InfoCard icon={Globe} title="System & Application">
                <InfoRow label="Domain">
                  {v("domain_name") ? <ExtLink href={`https://${v("domain_name")}`} text={v("domain_name")} /> : "-"}
                </InfoRow>
                <InfoRow label="Application URL">
                  {v("application_url") ? <ExtLink href={v("application_url")} text={v("application_url")} /> : "-"}
                </InfoRow>
                <InfoRow label="Staging URL">
                  {v("staging_url") ? <ExtLink href={v("staging_url")} text={v("staging_url")} /> : "-"}
                </InfoRow>
              </InfoCard>
              <InfoCard icon={Cloud} title="Hosting & Infrastructure">
                <InfoRow label="Hosting provider">{dash("hosting_provider")}</InfoRow>
                <InfoRow label="Hosting panel">{dash("hosting_panel")}</InfoRow>
                <InfoRow label="Server name">{dash("server_name")}</InfoRow>
                <InfoRow label="Server IP">{dash("server_ip")}</InfoRow>
              </InfoCard>
              <InfoCard icon={Database} title="Server & Database">
                <InfoRow label="Database">{dash("database")}</InfoRow>
                <InfoRow label="Technology stack">{dash("technology_stack")}</InfoRow>
                <InfoRow label="Deployment method">
                  {v("deployment_method") ? DEPLOYMENT_OPTIONS[v("deployment_method")] ?? v("deployment_method") : "-"}
                </InfoRow>
              </InfoCard>
              <InfoCard icon={FileText} title="Documentation">
                <InfoRow label="Documentation link">
                  {v("documentation_url") ? <ExtLink href={v("documentation_url")} text={v("documentation_url")} /> : "-"}
                </InfoRow>
                <InfoRow label="Technical documentation">
                  {doc ? (
                    <span className="inline-flex flex-wrap justify-end gap-2">
                      <Button variant="secondary" size="sm" onClick={() => setShowDoc(!showDoc)}>
                        {showDoc ? <EyeOff className="h-3.5 w-3.5" aria-hidden="true" /> : <Eye className="h-3.5 w-3.5" aria-hidden="true" />}
                        {showDoc ? "Hide" : "Preview"}
                      </Button>
                      <Button variant="secondary" size="sm" onClick={() => downloadText("technical-documentation.txt", doc)}>
                        <Download className="h-3.5 w-3.5" aria-hidden="true" />
                        Download Docs
                      </Button>
                    </span>
                  ) : (
                    "-"
                  )}
                </InfoRow>
                {doc && showDoc && (
                  <div className="py-3">
                    <div className="max-h-64 overflow-auto whitespace-pre-wrap rounded-md bg-gray-50 p-3 text-[0.85rem] text-ink">{doc}</div>
                  </div>
                )}
              </InfoCard>
            </div>
          </div>
        );
      })()}

      {editing && (
        <Modal title="Edit technical details" size="lg" onClose={() => setEditing(false)}>
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            {FIELDS.map((f) => (
              <label key={f.key} className={f.wide ? "col-span-2" : ""}>
                <span className="text-gray-600">{f.label}</span>
                {f.type === "textarea" ? (
                  <textarea
                    rows={5}
                    value={form[f.key] ?? ""}
                    onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
                    className={INPUT}
                  />
                ) : f.type === "select" ? (
                  <select
                    value={form[f.key] ?? ""}
                    onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
                    className={INPUT}
                  >
                    <option value="">Not set</option>
                    {Object.entries(DEPLOYMENT_OPTIONS).map(([k, label]) => (
                      <option key={k} value={k}>
                        {label}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    type={f.type === "url" ? "url" : "text"}
                    value={form[f.key] ?? ""}
                    onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
                    className={INPUT}
                  />
                )}
                {f.key === "credentials_reference" && (
                  <span className="mt-1 block text-xs text-amber-700">
                    Say where the credentials are kept (e.g. the password-manager entry name). Never type the
                    password here.
                  </span>
                )}
              </label>
            ))}
          </div>
          {save.isError && <p className="text-xs text-red-600">{apiErrorText(save.error)}</p>}
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => save.mutate()}
              disabled={save.isPending}
              className="rounded-md bg-gray-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-gray-800 disabled:opacity-50"
            >
              {save.isPending ? "Saving…" : "Save"}
            </button>
            <button
              type="button"
              onClick={() => setEditing(false)}
              className="rounded-md border border-gray-300 px-3 py-1.5 text-xs text-gray-700 hover:bg-gray-50"
            >
              Cancel
            </button>
          </div>
        </div>
        </Modal>
      )}
    </div>
  );
}
