"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { createPhase, updatePhase, type Phase } from "@/lib/phases-api";
import { firstError } from "@/lib/errors";
import { Button } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";

export function PhaseModal({
  projectId,
  item,
  nextOrder,
  onClose,
}: {
  projectId: number;
  item: Phase | null;
  nextOrder: number;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const isEdit = !!item;
  const [name, setName] = useState(item?.name ?? "");
  const [order, setOrder] = useState(String(item?.order ?? nextOrder));
  const [status, setStatus] = useState<Phase["status"]>(item?.status ?? "planned");
  const [start, setStart] = useState(item?.start_date ?? "");
  const [end, setEnd] = useState(item?.end_date ?? "");
  const [percent, setPercent] = useState(item?.payment_percent ? String(Number(item.payment_percent)) : "");
  const [error, setError] = useState("");

  const mutation = useMutation({
    mutationFn: () => {
      const payload = {
        project: projectId,
        name: name.trim(),
        order: Number(order) || 1,
        status,
        start_date: start || null,
        end_date: end || null,
        payment_percent: percent === "" ? null : percent,
      };
      return isEdit ? updatePhase(item!.id, payload) : createPhase(payload);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["project-phases", projectId] });
      queryClient.invalidateQueries({ queryKey: ["phases", projectId] });
      onClose();
    },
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
      title={isEdit ? "Edit phase" : "Add phase"}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" form="phase-form" disabled={mutation.isPending}>
            {mutation.isPending ? "Saving…" : "Save"}
          </Button>
        </>
      }
    >
      <form id="phase-form" onSubmit={submit} className="space-y-4 text-[0.9rem]">
        <Field label="Name">
          <Input value={name} onChange={(e) => setName(e.target.value)} autoFocus />
        </Field>
        <div className="grid grid-cols-3 gap-3">
          <Field label="Order">
            <Input type="number" min="1" value={order} onChange={(e) => setOrder(e.target.value)} />
          </Field>
          <Field label="Status">
            <Select value={status} onChange={(e) => setStatus(e.target.value as Phase["status"])}>
              <option value="planned">Planned</option>
              <option value="in_progress">In progress</option>
              <option value="completed">Completed</option>
            </Select>
          </Field>
          <Field label="Payment (%)">
            <Input
              type="number"
              min="0"
              max="100"
              step="0.01"
              placeholder="none"
              value={percent}
              onChange={(e) => setPercent(e.target.value)}
            />
          </Field>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Start date">
            <Input type="date" value={start} onChange={(e) => setStart(e.target.value)} />
          </Field>
          <Field label="End date">
            <Input type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
          </Field>
        </div>
        <p className="text-xs text-muted">
          Payment is the share of the project price due when this phase completes. All phases together can
          allocate up to 100%.
        </p>
        {error && <p className="text-[0.85rem] text-red-600">{error}</p>}
      </form>
    </Modal>
  );
}
