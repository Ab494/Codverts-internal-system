"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ClientSelect } from "@/components/client-select";
import { InvoicePicker } from "@/components/invoice-picker";
import { SkillPicker } from "@/components/skill-picker";
import { DeveloperPicker, PersonSelect } from "@/components/team-pickers";
import { addProjectMember, apiErrorText, createProject, fetchProjects } from "@/lib/projects-api";
import { CORE_MODULES, createProjectModule } from "@/lib/project-parts-api";
import { Button } from "@/components/ui/button";
import { Input, Select, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";

const LABEL = "mb-1 block text-sm font-medium text-gray-700";

export function NewProjectModal({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [kind, setKind] = useState<"custom" | "saas">("custom");
  const [clientId, setClientId] = useState("");
  const [invoiceId, setInvoiceId] = useState("");
  const [invoiceClient, setInvoiceClient] = useState("");
  const [name, setName] = useState("");
  const [basedOn, setBasedOn] = useState("");
  const [description, setDescription] = useState("");
  const [requirements, setRequirements] = useState("");
  const [status, setStatus] = useState("planning");
  const [priority, setPriority] = useState("medium");
  const [startDate, setStartDate] = useState(new Date().toISOString().slice(0, 10));
  const [deadline, setDeadline] = useState("");
  const [managerId, setManagerId] = useState("");
  const [developers, setDevelopers] = useState<number[]>([]);
  const [repositoryUrl, setRepositoryUrl] = useState("");
  const [technologies, setTechnologies] = useState<number[]>([]);
  const [coreModules, setCoreModules] = useState(true);
  const [error, setError] = useState("");

  const { data: existing } = useQuery({ queryKey: ["projects-filter"], queryFn: () => fetchProjects() });

  const mutation = useMutation({
    mutationFn: async () => {
      const project = await createProject({
        ...(kind === "custom" ? { client: Number(clientId) } : {}),
        kind,
        name,
        description: description || undefined,
        requirements: requirements || undefined,
        status,
        priority,
        start_date: startDate || undefined,
        deadline: deadline || undefined,
        project_manager: managerId ? Number(managerId) : undefined,
        repository_url: repositoryUrl || undefined,
        technologies,
        based_on: basedOn ? Number(basedOn) : undefined,
        invoice: invoiceId ? Number(invoiceId) : undefined,
      });
      await Promise.allSettled(developers.map((u) => addProjectMember(project.id, u, "developer")));
      if (coreModules) {
        await Promise.allSettled(CORE_MODULES.map((m) => createProjectModule({ project: project.id, name: m })));
      }
      return project;
    },
    onSuccess: (project) => {
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
      router.push(`/dashboard/projects/${project.id}`);
    },
    onError: (e) => setError(apiErrorText(e)),
  });

  function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (kind === "custom" && !clientId) {
      setError("Choose the client this system is built for.");
      return;
    }
    mutation.mutate();
  }

  return (
    <Modal
      title="New system"
      size="lg"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" form="new-system-form" disabled={mutation.isPending}>
            {mutation.isPending ? "Creating…" : "Create system"}
          </Button>
        </>
      }
    >
      <p className="mb-4 -mt-2 text-[0.85rem] text-muted">
        Not linked to a sales order. To start from an accepted order, use Sales Orders instead.
      </p>
      <form id="new-system-form" onSubmit={submit} className="space-y-4 text-[0.9rem]">
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className={LABEL}>Type</label>
            <Select value={kind} onChange={(e) => setKind(e.target.value as "custom" | "saas")}>
              <option value="custom">Custom (built for one client)</option>
              <option value="saas">SaaS platform (monthly subscription)</option>
            </Select>
          </div>
          <div>
            <label className={LABEL}>System name</label>
            <Input required value={name} onChange={(e) => setName(e.target.value)} />
          </div>
        </div>

        {kind === "custom" ? (
          <div>
            <label className={LABEL}>Client</label>
            <ClientSelect
              value={clientId}
              onChange={(v) => {
                setClientId(v);
                if (invoiceId && invoiceClient !== v) setInvoiceId("");
              }}
            />
          </div>
        ) : (
          <p className="rounded-control bg-brand-50 px-3 py-2 text-[0.85rem] text-brand-800">
            A SaaS platform has no single client. Add each subscriber as a deployment once it is created.
          </p>
        )}

        <InvoicePicker
          label="Invoice (optional)"
          value={invoiceId}
          onChange={setInvoiceId}
          onPick={(inv) => {
            setInvoiceClient(inv ? String(inv.client) : "");
            if (inv && kind === "custom") setClientId(String(inv.client));
          }}
          clientId={kind === "custom" && clientId ? clientId : undefined}
        />

        <div>
          <label className={LABEL}>Based on (optional)</label>
          <Select value={basedOn} onChange={(e) => setBasedOn(e.target.value)}>
            <option value="">Built from scratch</option>
            {existing?.results.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </Select>
        </div>

        <div>
          <label className={LABEL}>Description</label>
          <Textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
        </div>

        <div>
          <label className={LABEL}>Requirements</label>
          <Textarea
            rows={3}
            value={requirements}
            onChange={(e) => setRequirements(e.target.value)}
            placeholder="What the system must deliver. Use - for bullets."
          />
        </div>

        <div className="grid gap-4" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))" }}>
          <div>
            <label className={LABEL}>Status</label>
            <Select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="planning">Planning</option>
              <option value="active">Active</option>
              <option value="on_hold">On hold</option>
            </Select>
          </div>
          <div>
            <label className={LABEL}>Priority</label>
            <Select value={priority} onChange={(e) => setPriority(e.target.value)}>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </Select>
          </div>
          <div>
            <label className={LABEL}>Start</label>
            <Input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
          </div>
          <div>
            <label className={LABEL}>Deadline</label>
            <Input type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className={LABEL}>Project manager</label>
            <PersonSelect value={managerId} onChange={setManagerId} />
          </div>
          <div>
            <label className={LABEL}>GitHub repository</label>
            <Input
              type="url"
              value={repositoryUrl}
              onChange={(e) => setRepositoryUrl(e.target.value)}
              placeholder="https://github.com/…"
            />
          </div>
        </div>

        <div>
          <label className={LABEL}>Developers</label>
          <DeveloperPicker value={developers} onChange={setDevelopers} />
        </div>

        <div>
          <label className={LABEL}>Technologies</label>
          <SkillPicker value={technologies} onChange={setTechnologies} />
        </div>

        <label className="flex items-start gap-2 text-gray-700">
          <input
            type="checkbox"
            checked={coreModules}
            onChange={(e) => setCoreModules(e.target.checked)}
            className="mt-1 h-4 w-4"
          />
          <span>
            Start with the five core modules
            <span className="block text-xs text-muted">{CORE_MODULES.join(", ")}</span>
          </span>
        </label>

        {error && <p className="text-[0.85rem] text-red-600">{error}</p>}
      </form>
    </Modal>
  );
}
