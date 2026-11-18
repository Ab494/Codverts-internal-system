"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createRole, fetchPermissionCatalogue, updateRole } from "@/lib/admin-api";
import { firstError } from "@/lib/errors";
import type { Role } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { cn } from "@/lib/cn";
import { useCan } from "@/lib/use-can";

const PROTECTED = ["super-admin", "administrator"];

/** details = name only, permissions = checkboxes only, new = both. */
export type RoleModalMode = "new" | "details" | "permissions";

export function RoleModal({
  role,
  mode,
  onClose,
}: {
  role: Role | null;
  mode: RoleModalMode;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const { can } = useCan();
  const locked = !!role && PROTECTED.includes(role.slug);
  const readOnly = mode === "permissions" && (locked || !can("administration.edit_role_permissions"));
  const showName = mode !== "permissions";
  const showPerms = mode !== "details";
  const [name, setName] = useState(role?.name ?? "");
  const [codes, setCodes] = useState<string[]>(role?.permissions ?? []);
  const [open, setOpen] = useState<string | null>(null);
  const [error, setError] = useState("");

  const { data: groups } = useQuery({
    queryKey: ["permission-catalogue"],
    queryFn: fetchPermissionCatalogue,
    enabled: showPerms,
  });

  const save = useMutation({
    mutationFn: () => {
      if (mode === "new") return createRole({ name: name.trim(), description: "", permission_codes: codes });
      if (mode === "details") return updateRole(role!.id, { name: name.trim() });
      return updateRole(role!.id, { permission_codes: codes });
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
    if (showName && !name.trim()) {
      setError("Name is required.");
      return;
    }
    save.mutate();
  }

  const title =
    mode === "new" ? "Add role" : mode === "details" ? `Edit ${role!.name}` : `Edit roles: ${role!.name}`;

  return (
    <Modal title={title} size={showPerms ? "lg" : "md"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {showName && (
          <Field label="Name">
            <Input value={name} onChange={(e) => setName(e.target.value)} autoFocus />
          </Field>
        )}

        {showPerms && (
          <div>
            {locked && (
              <p className="mb-3 rounded-md bg-gray-50 p-3 text-sm text-muted">
                This role always has every permission and cannot be changed.
              </p>
            )}
            <div className="grid items-start gap-3 sm:grid-cols-3">
              {groups?.map((g) => {
                const on = locked ? g.actions.length : g.actions.filter((a) => codes.includes(a.code)).length;
                const isOpen = open === g.module;
                return (
                  <div key={g.module} className="overflow-hidden rounded-control bg-info text-white">
                    <button
                      type="button"
                      onClick={() => setOpen(isOpen ? null : g.module)}
                      className="flex w-full items-center justify-between px-3 py-2.5 text-left text-sm font-medium transition-colors hover:bg-info-dark"
                    >
                      <span>{g.label}</span>
                      {on > 0 && <span className="ml-2 rounded-full bg-white/25 px-2 py-0.5 text-xs">{on}</span>}
                    </button>
                    {isOpen && (
                      <div className="space-y-2 border-t border-white/20 px-3 py-3">
                        {g.actions.map((a) => (
                          <label key={a.code} className="flex items-start gap-2 text-xs font-bold">
                            <input
                              type="checkbox"
                              className="mt-0.5"
                              checked={locked || codes.includes(a.code)}
                              disabled={readOnly}
                              onChange={() => toggle(a.code)}
                            />
                            {a.label}
                          </label>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {readOnly ? "Close" : "Cancel"}
          </Button>
          {!readOnly && (
            <Button type="submit" variant="info" disabled={save.isPending}>
              {save.isPending ? "Saving…" : "Save"}
            </Button>
          )}
        </div>
      </form>
    </Modal>
  );
}
