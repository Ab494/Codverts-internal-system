"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Modal } from "@/components/ui/modal";
import { Button } from "@/components/ui/button";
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

export function TechnicalRecordPanel({ projectId, embedded = false }: { projectId: number; embedded?: boolean }) {
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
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
      <div className="mb-3 flex items-center justify-between">
        {embedded ? (
          <span />
        ) : (
          <h2 className="font-semibold text-gray-900">Technical details</h2>
        )}
        {!editing && !isLoading && !isError && (
          <Button variant="info" onClick={startEdit}>
            {record ? "Edit" : "Add details"}
          </Button>
        )}
      </div>

      {isLoading && <p className="text-gray-400">Loading…</p>}
      {isError && <p className="text-red-600">Could not load technical details.</p>}

      {!isLoading && !isError && !editing && !record && (
        <p className="text-gray-400">No technical details recorded yet.</p>
      )}

      {!isLoading && !isError && !editing && record && (
        <div>
          <dl className="divide-y divide-line">
            {FIELDS.filter((f) => f.type !== "textarea").map((f) => {
              const v = valueOf(record, f.key);
              let shown: React.ReactNode = v || "-";
              if (v && f.type === "url") {
                shown = (
                  <a href={v} target="_blank" rel="noopener noreferrer" className="text-info hover:underline">
                    {v}
                  </a>
                );
              } else if (v && f.type === "select") {
                shown = DEPLOYMENT_OPTIONS[v] ?? v;
              }
              return (
                <div key={f.key} className="flex items-start justify-between gap-4 py-2.5 text-[15px]">
                  <dt className="text-muted">{f.label}</dt>
                  <dd className="break-words text-right font-medium text-ink">{shown}</dd>
                </div>
              );
            })}
          </dl>
          {valueOf(record, "documentation") && (
            <div className="mt-4 border-t border-line pt-3">
              <p className="mb-1 text-[15px] text-muted">Technical documentation</p>
              <div className="max-h-64 overflow-auto whitespace-pre-wrap rounded-md bg-gray-50 p-3 text-[15px] text-ink">
                {valueOf(record, "documentation")}
              </div>
            </div>
          )}
        </div>
      )}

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
