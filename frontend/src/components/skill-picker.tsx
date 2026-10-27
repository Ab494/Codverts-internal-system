"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createSkill, fetchSkills } from "@/lib/team-api";
import { apiErrorText } from "@/lib/projects-api";

export function SkillPicker({
  value,
  onChange,
}: {
  value: number[];
  onChange: (ids: number[]) => void;
}) {
  const qc = useQueryClient();
  const [newName, setNewName] = useState("");
  const { data, isLoading, isError } = useQuery({ queryKey: ["skills"], queryFn: fetchSkills });

  const add = useMutation({
    mutationFn: async (name: string) => {
      const existing = data?.find((s) => s.name.toLowerCase() === name.toLowerCase());
      return existing ?? (await createSkill(name));
    },
    onSuccess: (skill) => {
      qc.invalidateQueries({ queryKey: ["skills"] });
      if (!value.includes(skill.id)) onChange([...value, skill.id]);
      setNewName("");
    },
  });

  function toggle(id: number) {
    onChange(value.includes(id) ? value.filter((v) => v !== id) : [...value, id]);
  }

  function submitNew() {
    const name = newName.trim();
    if (name && !add.isPending) add.mutate(name);
  }

  return (
    <div className="space-y-3">
      <p className="text-xs text-gray-500">
        The languages, frameworks and tools this project uses. These are the same tags used for
        developer skills on Team profiles.
      </p>

      {isLoading && <p className="text-sm text-gray-500">Loading technologies…</p>}
      {isError && <p className="text-sm text-red-600">Could not load the technologies list.</p>}

      {data && data.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {data.map((s) => {
            const on = value.includes(s.id);
            return (
              <button
                key={s.id}
                type="button"
                onClick={() => toggle(s.id)}
                aria-pressed={on}
                className={`rounded-full border px-3 py-1 text-xs transition-colors ${
                  on
                    ? "border-gray-900 bg-gray-900 text-white"
                    : "border-gray-300 bg-white text-gray-700 hover:bg-gray-50"
                }`}
              >
                {s.name}
              </button>
            );
          })}
        </div>
      )}
      {data && data.length === 0 && (
        <p className="text-sm text-gray-500">No technologies yet. Add the first one below.</p>
      )}

      <div className="flex gap-2">
        <input
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              submitNew();
            }
          }}
          placeholder="Add a technology, e.g. Django"
          className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none"
        />
        <button
          type="button"
          onClick={submitNew}
          disabled={!newName.trim() || add.isPending}
          className="shrink-0 rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50"
        >
          {add.isPending ? "Adding…" : "Add"}
        </button>
      </div>
      {add.isError && <p className="text-xs text-red-600">{apiErrorText(add.error)}</p>}
    </div>
  );
}
