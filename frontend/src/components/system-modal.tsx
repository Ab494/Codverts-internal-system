"use client";

import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { createSystem, updateSystem, type SystemPayload } from "@/lib/systems-api";
import { firstError } from "@/lib/errors";
import type { System } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";

export function SystemModal({
  system,
  onClose,
  onSaved,
}: {
  system: System | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const isEdit = !!system;
  const [form, setForm] = useState<SystemPayload>({
    name: system?.name ?? "",
    kind: system?.kind ?? "custom",
    status: system?.status ?? "in_development",
    description: system?.description ?? "",
    repository_url: system?.repository_url ?? "",
  });
  const [error, setError] = useState("");

  const mutation = useMutation({
    mutationFn: () => {
      const payload = { ...form, name: form.name.trim() };
      return isEdit ? updateSystem(system!.id, payload) : createSystem(payload);
    },
    onSuccess: onSaved,
    onError: (err) => setError(firstError(err)),
  });

  function set<K extends keyof SystemPayload>(key: K, value: SystemPayload[K]) {
    setForm((f) => ({ ...f, [key]: value }));
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (!form.name.trim()) {
      setError("Name is required.");
      return;
    }
    mutation.mutate();
  }

  return (
    <Modal
      title={isEdit ? "Edit system" : "New system"}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" form="system-form" disabled={mutation.isPending}>
            {mutation.isPending ? "Saving…" : "Save"}
          </Button>
        </>
      }
    >
      <form id="system-form" onSubmit={submit} className="space-y-4 text-[15px]">
        <Field label="Name">
          <Input value={form.name} onChange={(e) => set("name", e.target.value)} autoFocus />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Type">
            <Select value={form.kind} onChange={(e) => set("kind", e.target.value as System["kind"])}>
              <option value="custom">Custom (one client)</option>
              <option value="saas">SaaS (subscription)</option>
            </Select>
          </Field>
          <Field label="Status">
            <Select value={form.status} onChange={(e) => set("status", e.target.value as System["status"])}>
              <option value="in_development">In development</option>
              <option value="active">Active</option>
              <option value="retired">Retired</option>
            </Select>
          </Field>
        </div>
        <Field label="Description">
          <Textarea rows={3} value={form.description} onChange={(e) => set("description", e.target.value)} />
        </Field>
        <Field label="Repository URL">
          <Input
            type="url"
            placeholder="https://github.com/…"
            value={form.repository_url}
            onChange={(e) => set("repository_url", e.target.value)}
          />
        </Field>
        {error && <p className="text-[14px] text-red-600">{error}</p>}
      </form>
    </Modal>
  );
}
