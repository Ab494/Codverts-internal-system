"use client";

import { Can } from "@/components/can";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import {
  createProjectDeployment,
  fetchProjectDeployments,
  updateProjectDeployment,
  type DeploymentInput,
  type ProjectDeployment,
} from "@/lib/project-parts-api";
import { deploymentEnvironments, type DeploymentEnvironment } from "@/lib/systems-api";
import { firstError } from "@/lib/errors";
import { formatDate, formatMoney } from "@/lib/format";
import { ClientSelect } from "@/components/client-select";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";

const TH = "whitespace-nowrap px-4 py-3 font-medium";
const TD = "px-4 py-2.5";

function DeploymentForm({
  projectId,
  isSaas,
  item,
  onClose,
  onSaved,
}: {
  projectId: number;
  isSaas: boolean;
  item: ProjectDeployment | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const isEdit = !!item;
  const [clientId, setClientId] = useState(item ? String(item.client) : "");
  const [status, setStatus] = useState<ProjectDeployment["status"]>(item?.status ?? "active");
  const [environment, setEnvironment] = useState<DeploymentEnvironment>(item?.environment ?? "");
  const [url, setUrl] = useState(item?.environment_url ?? "");
  const [host, setHost] = useState(item?.host ?? "");
  const [startedOn, setStartedOn] = useState(item?.started_on ?? "");
  const [plan, setPlan] = useState(item?.plan ?? "");
  const [price, setPrice] = useState(item?.monthly_price ?? "");
  const [notes, setNotes] = useState(item?.notes ?? "");
  const [error, setError] = useState("");

  const mutation = useMutation({
    mutationFn: () => {
      const payload: DeploymentInput = {
        project: projectId,
        client: Number(clientId),
        status,
        environment,
        environment_url: url,
        host,
        started_on: startedOn || null,
        plan: isSaas ? plan : "",
        monthly_price: isSaas && price ? price : null,
        notes,
      };
      return isEdit ? updateProjectDeployment(item!.id, payload) : createProjectDeployment(payload);
    },
    onSuccess: onSaved,
    onError: (err) => setError(firstError(err)),
  });

  function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (!clientId) {
      setError("Choose the client running this system.");
      return;
    }
    mutation.mutate();
  }

  return (
    <Modal
      title={isEdit ? "Edit deployment" : "Add deployment"}
      size="lg"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" form="project-deployment-form" disabled={mutation.isPending}>
            {mutation.isPending ? "Saving…" : "Save"}
          </Button>
        </>
      }
    >
      <form id="project-deployment-form" onSubmit={submit} className="space-y-4 text-[0.9rem]">
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-sm font-medium text-gray-700">Client</label>
            <ClientSelect value={clientId} onChange={setClientId} />
          </div>
          <Field label="Status">
            <Select value={status} onChange={(e) => setStatus(e.target.value as ProjectDeployment["status"])}>
              <option value="active">Active</option>
              <option value="suspended">Suspended</option>
              <option value="decommissioned">Decommissioned</option>
            </Select>
          </Field>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Environment">
            <Select value={environment} onChange={(event) => setEnvironment(event.target.value as DeploymentEnvironment)}>
              {Object.entries(deploymentEnvironments).map(([value, label]) =>
                <option key={value} value={value}>{label}</option>)}
            </Select>
          </Field>
          <Field label="Address (URL)">
            <Input type="url" placeholder="https://…" value={url} onChange={(e) => setUrl(e.target.value)} />
          </Field>
          <Field label="Host / server">
            <Input placeholder="e.g. VPS, cPanel" value={host} onChange={(e) => setHost(e.target.value)} />
          </Field>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Started on">
            <Input type="date" value={startedOn} onChange={(e) => setStartedOn(e.target.value)} />
          </Field>
          {isSaas && (
            <>
              <Field label="Plan">
                <Input placeholder="e.g. Basic" value={plan} onChange={(e) => setPlan(e.target.value)} />
              </Field>
              <Field label="Monthly price (KES)">
                <Input type="number" min="0" step="0.01" value={price} onChange={(e) => setPrice(e.target.value)} />
              </Field>
            </>
          )}
        </div>
        <Field label="Notes">
          <Textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
        </Field>
        {error && <p className="text-[0.85rem] text-red-600">{error}</p>}
      </form>
    </Modal>
  );
}

export function ProjectDeploymentsPanel({ projectId, isSaas }: { projectId: number; isSaas: boolean }) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState<ProjectDeployment | "new" | null>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["project-deployments", projectId],
    queryFn: () => fetchProjectDeployments(projectId),
  });

  function refresh() {
    queryClient.invalidateQueries({ queryKey: ["project-deployments", projectId] });
    queryClient.invalidateQueries({ queryKey: ["project", projectId] });
    queryClient.invalidateQueries({ queryKey: ["projects"] });
  }

  const deployments = data ?? [];
  const paying = deployments.filter((d) => d.status === "active" && d.monthly_price);
  const mrr = paying.reduce((sum, d) => sum + Number(d.monthly_price), 0);

  return (
    <section className="rounded-card border border-line bg-surface shadow-card">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
        <div>
          <h2 className="text-base font-semibold text-ink">Deployments</h2>
          <p className="text-[0.85rem] text-muted">
            {isSaas ? "The clients subscribed to this platform." : "Where this system runs for its client."}
          </p>
        </div>
        <Can code="systems.add_deployments">
          <Button onClick={() => setForm("new")}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Add deployment
          </Button>
        </Can>
      </header>

      {isSaas && deployments.length > 0 && (
        <div className="flex items-center justify-between border-b border-line px-4 py-3 text-[0.85rem]">
          <span className="text-muted">Monthly recurring</span>
          <span className="font-medium text-ink">
            {formatMoney(mrr)}
            <span className="font-normal text-muted"> · {paying.length} paying</span>
          </span>
        </div>
      )}

      {isError ? (
        <p className="p-4 text-[0.9rem] text-red-600">Failed to load deployments.</p>
      ) : isLoading ? (
        <div className="p-4">
          <Skeleton className="h-24 w-full" />
        </div>
      ) : deployments.length === 0 ? (
        <div className="p-4">
          <EmptyState
            title="No deployments yet"
            description="A deployment is one client running this system, with its address and server."
          />
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[0.9rem]">
            <thead className="border-b border-line bg-gray-50 text-gray-600">
              <tr>
                <th className={TH}>Client</th>
                <th className={TH}>Address</th>
                <th className={TH}>Host</th>
                <th className={TH}>Status</th>
                <th className={TH}>Started</th>
                {isSaas && <th className={TH}>Plan</th>}
                {isSaas && <th className={TH}>Monthly price</th>}
                <th className={`${TH} text-right`}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {deployments.map((d) => (
                <tr key={d.id} className="border-b border-line last:border-0 even:bg-gray-50/60">
                  <td className={`${TD} font-medium text-ink`}>{d.client_name}</td>
                  <td className={TD}>
                    {d.environment_url ? (
                      <a href={d.environment_url} target="_blank" rel="noopener noreferrer" className="text-info hover:underline">
                        {d.environment_url.replace(/^https?:\/\//, "")}
                      </a>
                    ) : (
                      "-"
                    )}
                  </td>
                  <td className={`${TD} text-gray-600`}>{d.host || "-"}</td>
                  <td className={TD}>
                    <StatusBadge status={d.status} className="text-xs" />
                  </td>
                  <td className={`${TD} whitespace-nowrap text-gray-600`}>{formatDate(d.started_on)}</td>
                  {isSaas && <td className={`${TD} text-gray-600`}>{d.plan || "-"}</td>}
                  {isSaas && (
                    <td className={`${TD} whitespace-nowrap text-gray-600`}>
                      {d.monthly_price ? formatMoney(d.monthly_price) : "-"}
                    </td>
                  )}
                  <td className={TD}>
                    <div className="flex justify-end">
                      <Can code="systems.edit_deployments">
                        <Button variant="info" size="sm" onClick={() => setForm(d)}>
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
        <DeploymentForm
          projectId={projectId}
          isSaas={isSaas}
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
