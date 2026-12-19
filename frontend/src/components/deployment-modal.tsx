"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { createDeployment, updateDeployment, type DeploymentPayload } from "@/lib/systems-api";
import { deploymentEnvironments, type DeploymentEnvironment } from "@/lib/systems-api";
import { firstError } from "@/lib/errors";
import type { Deployment } from "@/lib/types";
import { ClientSelect } from "@/components/client-select";
import { Button } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";

export function DeploymentModal({
  systemId,
  isSaas,
  item,
  onClose,
}: {
  systemId: number;
  isSaas: boolean;
  item: (Deployment & { environment?: DeploymentEnvironment }) | null;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const isEdit = !!item;
  const [clientId, setClientId] = useState(item ? String(item.client) : "");
  const [status, setStatus] = useState<Deployment["status"]>(item?.status ?? "active");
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
      const payload: DeploymentPayload = {
        system: systemId,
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
      return isEdit ? updateDeployment(item!.id, payload) : createDeployment(payload);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["system-deployments", systemId] });
      queryClient.invalidateQueries({ queryKey: ["system", systemId] });
      queryClient.invalidateQueries({ queryKey: ["systems"] });
      onClose();
    },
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
          <Button type="submit" form="deployment-form" disabled={mutation.isPending}>
            {mutation.isPending ? "Saving…" : "Save"}
          </Button>
        </>
      }
    >
      <form id="deployment-form" onSubmit={submit} className="space-y-4 text-[0.9rem]">
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-sm font-medium text-gray-700">Client</label>
            <ClientSelect value={clientId} onChange={setClientId} />
          </div>
          <Field label="Status">
            <Select value={status} onChange={(e) => setStatus(e.target.value as Deployment["status"])}>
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
            <Input placeholder="e.g. VPS 31.220.x.x, cPanel" value={host} onChange={(e) => setHost(e.target.value)} />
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
