"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { createModule, updateModule } from "@/lib/systems-api";
import { firstError } from "@/lib/errors";
import type { SystemModule } from "@/lib/types";
import { PersonSelect } from "@/components/team-pickers";
import { Button } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";

export function ModuleModal({
  systemId,
  item,
  onClose,
}: {
  systemId: number;
  item: SystemModule | null;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const isEdit = !!item;
  const [name, setName] = useState(item?.name ?? "");
  const [description, setDescription] = useState(item?.description ?? "");
  const [status, setStatus] = useState<SystemModule["status"]>(item?.status ?? "planned");
  const [ownerId, setOwnerId] = useState(item?.owner ? String(item.owner) : "");
  const [error, setError] = useState("");

  const mutation = useMutation({
    mutationFn: () => {
      const payload = {
        system: systemId,
        name: name.trim(),
        description,
        status,
        owner: ownerId ? Number(ownerId) : null,
      };
      return isEdit ? updateModule(item!.id, payload) : createModule(payload);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["system-modules", systemId] });
      queryClient.invalidateQueries({ queryKey: ["system", systemId] });
      queryClient.invalidateQueries({ queryKey: ["systems"] });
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
      title={isEdit ? "Edit module" : "Add module"}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" form="module-form" disabled={mutation.isPending}>
            {mutation.isPending ? "Saving…" : "Save"}
          </Button>
        </>
      }
    >
      <form id="module-form" onSubmit={submit} className="space-y-4 text-[0.9rem]">
        <Field label="Name">
          <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. POS, Inventory, SMS" autoFocus />
        </Field>
        <Field label="Description">
          <Textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Status">
            <Select value={status} onChange={(e) => setStatus(e.target.value as SystemModule["status"])}>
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
