"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchSystems } from "@/lib/systems-api";
import { Input, Select } from "@/components/ui/field";

export interface SystemChoice {
  mode: "none" | "existing" | "new";
  systemId: string;
  name: string;
  kind: "custom" | "saas";
}

export const EMPTY_SYSTEM_CHOICE: SystemChoice = { mode: "none", systemId: "", name: "", kind: "custom" };

/** The fields the projects API expects for a system choice. */
export function systemPayload(c: SystemChoice): {
  system?: number;
  new_system_name?: string;
  new_system_kind?: string;
} {
  if (c.mode === "existing" && c.systemId) return { system: Number(c.systemId) };
  if (c.mode === "new" && c.name.trim()) return { new_system_name: c.name.trim(), new_system_kind: c.kind };
  return {};
}

const NEW = "__new__";

export function SystemPicker({
  value,
  onChange,
}: {
  value: SystemChoice;
  onChange: (next: SystemChoice) => void;
}) {
  const { data, isError } = useQuery({ queryKey: ["systems", ""], queryFn: () => fetchSystems() });

  // Roles that cannot read systems simply do not see the picker.
  if (isError) return null;

  const selectValue = value.mode === "new" ? NEW : value.systemId;

  function handleSelect(v: string) {
    if (v === NEW) onChange({ ...value, mode: "new", systemId: "" });
    else if (v === "") onChange({ ...value, mode: "none", systemId: "", name: "" });
    else onChange({ ...value, mode: "existing", systemId: v, name: "" });
  }

  return (
    <div>
      <label className="mb-1 block text-sm font-medium text-gray-700">System</label>
      <Select value={selectValue} onChange={(e) => handleSelect(e.target.value)}>
        <option value="">No system yet</option>
        {data?.results.map((s) => (
          <option key={s.id} value={s.id}>
            {s.name}
          </option>
        ))}
        <option value={NEW}>+ New system…</option>
      </Select>
      {value.mode === "new" && (
        <div className="mt-2 grid gap-3 sm:grid-cols-2">
          <Input
            placeholder="New system name"
            value={value.name}
            onChange={(e) => onChange({ ...value, name: e.target.value })}
          />
          <Select value={value.kind} onChange={(e) => onChange({ ...value, kind: e.target.value as SystemChoice["kind"] })}>
            <option value="custom">Custom (one client)</option>
            <option value="saas">SaaS (subscription)</option>
          </Select>
        </div>
      )}
    </div>
  );
}
