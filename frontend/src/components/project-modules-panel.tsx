"use client";

import { Can } from "@/components/can";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import {
  CORE_MODULES,
  createProjectModule,
  fetchProjectModules,
  updateProjectModule,
  type ProjectModule,
} from "@/lib/project-parts-api";
import { firstError } from "@/lib/errors";
import { PersonSelect } from "@/components/team-pickers";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";

const TH = "whitespace-nowrap px-4 py-3 font-medium";
const TD = "px-4 py-2.5";

function ModuleForm({
  projectId,
  item,
  onClose,
  onSaved,
}: {
  projectId: number;
  item: ProjectModule | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const isEdit = !!item;
  const [name, setName] = useState(item?.name ?? "");
  const [description, setDescription] = useState(item?.description ?? "");
  const [status, setStatus] = useState<ProjectModule["status"]>(item?.status ?? "planned");
  const [ownerId, setOwnerId] = useState(item?.owner ? String(item.owner) : "");
  const [error, setError] = useState("");

  const mutation = useMutation({
    mutationFn: () => {
      const payload = {
        project: projectId,
        name: name.trim(),
        description,
        status,
        owner: ownerId ? Number(ownerId) : null,
      };
      return isEdit ? updateProjectModule(item!.id, payload) : createProjectModule(payload);
    },
    onSuccess: onSaved,
    onError: (err) => setError(firstError(err)),
  });

  function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (!name.trim()) {
      setError("Name is required.");
      return;
    }
    mutation.mutate();
  }

  return (
    <Modal
      title={isEdit ? "Edit module" : "Add module"}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" form="project-module-form" disabled={mutation.isPending}>
            {mutation.isPending ? "Saving…" : "Save"}
          </Button>
        </>
      }
    >
      <form id="project-module-form" onSubmit={submit} className="space-y-4 text-[0.9rem]">
        <Field label="Name">
          <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. POS, Reports" autoFocus />
        </Field>
        <Field label="Description">
          <Textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Status">
            <Select value={status} onChange={(e) => setStatus(e.target.value as ProjectModule["status"])}>
              <option value="planned">Planned</option>
              <option value="in_progress">In progress</option>
              <option value="live">Live</option>
            </Select>
          </Field>
          <div>
            <label className="mb-1 block text-sm font-medium text-gray-700">Owner</label>
            <PersonSelect value={ownerId} onChange={setOwnerId} />
          </div>
        </div>
        {error && <p className="text-[0.85rem] text-red-600">{error}</p>}
      </form>
    </Modal>
  );
}

export function ProjectModulesPanel({ projectId }: { projectId: number }) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState<ProjectModule | "new" | null>(null);
  const [actionError, setActionError] = useState("");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["project-modules", projectId],
    queryFn: () => fetchProjectModules(projectId),
  });

  function refresh() {
    queryClient.invalidateQueries({ queryKey: ["project-modules", projectId] });
    queryClient.invalidateQueries({ queryKey: ["project", projectId] });
    queryClient.invalidateQueries({ queryKey: ["projects"] });
  }

  const modules = data ?? [];
  const have = new Set(modules.map((m) => m.name.toLowerCase()));
  const missing = CORE_MODULES.filter((n) => !have.has(n.toLowerCase()));

  const addCore = useMutation({
    mutationFn: async () => {
      for (const name of missing) {
        await createProjectModule({ project: projectId, name });
      }
    },
    onSuccess: () => {
      setActionError("");
      refresh();
    },
    onError: (err) => {
      setActionError(firstError(err));
      refresh();
    },
  });

  return (
    <section className="rounded-card border border-line bg-surface shadow-card">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
        <div>
          <h2 className="text-base font-semibold text-ink">Modules</h2>
          <p className="text-[0.85rem] text-muted">The functional pieces of this system.</p>
        </div>
        <div className="flex items-center gap-2">
          {!isLoading && missing.length > 0 && (
            <Can code="systems.add_modules">
              <Button variant="secondary" disabled={addCore.isPending} onClick={() => addCore.mutate()}>
                {addCore.isPending ? "Adding…" : modules.length === 0 ? "Use the five core modules" : "Add missing core modules"}
              </Button>
            </Can>
          )}
          <Can code="systems.add_modules">
            <Button onClick={() => setForm("new")}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Add module
            </Button>
          </Can>
        </div>
      </header>

      {actionError && <p className="px-4 pt-3 text-[0.85rem] text-red-600">{actionError}</p>}

      {isError ? (
        <p className="p-4 text-[0.9rem] text-red-600">Failed to load modules.</p>
      ) : isLoading ? (
        <div className="p-4">
          <Skeleton className="h-24 w-full" />
        </div>
      ) : modules.length === 0 ? (
        <div className="p-4">
          <EmptyState
            title="No modules yet"
            description="Start from the five core modules (User Management, Device Inventory, POS, Commissions and Incentives, Reports), or add your own."
          />
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[0.9rem]">
            <thead className="border-b border-line bg-gray-50 text-gray-600">
              <tr>
                <th className={TH}>Module</th>
                <th className={TH}>Description</th>
                <th className={TH}>Status</th>
                <th className={TH}>Owner</th>
                <th className={`${TH} text-right`}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {modules.map((m) => (
                <tr key={m.id} className="border-b border-line last:border-0 even:bg-gray-50/60">
                  <td className={`${TD} font-medium text-ink`}>{m.name}</td>
                  <td className={`${TD} max-w-md truncate text-gray-600`}>{m.description || "-"}</td>
                  <td className={TD}>
                    <StatusBadge status={m.status} className="text-xs" />
                  </td>
                  <td className={`${TD} text-gray-600`}>{m.owner_name || "Unassigned"}</td>
                  <td className={TD}>
                    <div className="flex justify-end">
                      <Can code="systems.edit_modules">
                        <Button variant="info" size="sm" onClick={() => setForm(m)}>
                          Edit
                        </Button>
                      </Can>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {form && (
        <ModuleForm
          projectId={projectId}
          item={form === "new" ? null : form}
          onClose={() => setForm(null)}
          onSaved={() => {
            setForm(null);
            refresh();
          }}
        />
      )}
    </section>
  );
}
