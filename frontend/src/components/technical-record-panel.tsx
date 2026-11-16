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

const GROUPS: [string, string[]][] = [
  ["Domain & URLs", ["domain_name", "application_url", "staging_url"]],
  ["Hosting & server", ["hosting_provider", "hosting_panel", "server_name", "server_ip", "database"]],
  ["Stack & deployment", ["technology_stack", "deployment_method"]],
  ["Documentation", ["documentation_url", "credentials_reference", "documentation"]],
];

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
          <h3 className="text-gray-700">System details</h3>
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
        <div className="space-y-5">
          {GROUPS.map(([title, keys]) => (
            <div key={title}>
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">{title}</h4>
              <dl className="grid gap-x-6 gap-y-3 rounded-md border border-line p-4 sm:grid-cols-2 lg:grid-cols-3">
                {keys.map((key) => {
                  const f = FIELDS.find((x) => x.key === key)!;
                  const v = valueOf(record, key);
                  let shown: React.ReactNode = v || "—";
                  if (v && f.type === "url") {
                    shown = (
                      <a href={v} target="_blank" rel="noopener noreferrer" className="text-blue-600 hover:underline">
                        {v}
                      </a>
                    );
                  } else if (v && f.type === "select") {
                    shown = DEPLOYMENT_OPTIONS[v] ?? v;
                  } else if (v && f.type === "textarea") {
                    shown = (
                      <div className="max-h-64 overflow-auto whitespace-pre-wrap rounded-md bg-gray-50 p-3 font-normal">{v}</div>
                    );
                  }
                  return (
                    <div key={key} className={f.wide ? "sm:col-span-2 lg:col-span-3" : ""}>
                      <dt className="text-gray-500">{f.label}</dt>
                      <dd className="break-words font-medium text-gray-900">{shown}</dd>
                    </div>
                  );
                })}
              </dl>
            </div>
          ))}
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
