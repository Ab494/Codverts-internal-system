"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createRole, fetchPermissionCatalogue, updateRole } from "@/lib/admin-api";
import { firstError } from "@/lib/errors";
import type { Role } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { cn } from "@/lib/cn";

const PROTECTED = ["super-admin", "administrator"];

export function RoleModal({ role, onClose }: { role: Role | null; onClose: () => void }) {
  const qc = useQueryClient();
  const isEdit = !!role;
  const locked = !!role && PROTECTED.includes(role.slug);
  const [name, setName] = useState(role?.name ?? "");
  const [description, setDescription] = useState(role?.description ?? "");
  const [codes, setCodes] = useState<string[]>(role?.permissions ?? []);
  const [open, setOpen] = useState<string | null>(null);
  const [error, setError] = useState("");

  const { data: groups } = useQuery({ queryKey: ["permission-catalogue"], queryFn: fetchPermissionCatalogue });

  const save = useMutation({
    mutationFn: () => {
      const payload = { name: name.trim(), description, permission_codes: codes };
      return isEdit ? updateRole(role!.id, payload) : createRole(payload);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["roles"] });
      qc.invalidateQueries({ queryKey: ["me"] });
      onClose();
    },
    onError: (e) => setError(firstError(e)),
  });

  const toggle = (code: string) =>
    setCodes((cur) => (cur.includes(code) ? cur.filter((c) => c !== code) : [...cur, code]));

  function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (!name.trim()) {
      setError("Name is required.");
      return;
    }
    save.mutate();
  }

  const shown = open ? groups?.find((g) => g.module === open) : null;

  return (
    <Modal title={isEdit ? `Edit role: ${role!.name}` : "Add role"} size="lg" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Name">
            <Input value={name} onChange={(e) => setName(e.target.value)} disabled={locked || !!role?.is_system} />
          </Field>
          <Field label="Description">
            <Textarea rows={1} value={description} onChange={(e) => setDescription(e.target.value)} disabled={locked} />
          </Field>
        </div>

        {locked && (
          <p className="rounded-md bg-gray-50 p-3 text-sm text-muted">
            This role always has every permission and cannot be changed.
          </p>
        )}

        <div>
          <p className="mb-2 text-sm font-medium text-gray-700">Permissions</p>
          <div className="grid gap-3 sm:grid-cols-3">
            {groups?.map((g) => {
              const on = locked ? g.actions.length : g.actions.filter((a) => codes.includes(a.code)).length;
              return (
                <button
                  key={g.module}
                  type="button"
                  onClick={() => setOpen(open === g.module ? null : g.module)}
                  className={cn(
                    "flex items-center justify-between rounded-control bg-info px-3 py-2.5 text-left text-sm font-medium text-white transition-colors hover:bg-info-dark",
                    open === g.module && "ring-2 ring-offset-2 ring-info",
                  )}
                >
                  <span>{g.label}</span>
                  {on > 0 && (
                    <span className="ml-2 rounded-full bg-white/25 px-2 py-0.5 text-xs">{on}</span>
                  )}
                </button>
              );
            })}
          </div>
          {shown && (
            <div className="mt-3 grid gap-2 rounded-control bg-info/10 p-4 sm:grid-cols-2">
              {shown.actions.map((a) => (
                <label key={a.code} className="flex items-center gap-2 text-sm text-ink">
                  <input
                    type="checkbox"
                    checked={locked || codes.includes(a.code)}
                    disabled={locked}
                    onChange={() => toggle(a.code)}
                  />
                  {a.label}
                </label>
              ))}
            </div>
          )}
        </div>

        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {locked ? "Close" : "Cancel"}
          </Button>
          {!locked && (
            <Button type="submit" variant="info" disabled={save.isPending}>
              {save.isPending ? "Saving…" : "Save role"}
            </Button>
          )}
        </div>
      </form>
    </Modal>
  );
}
