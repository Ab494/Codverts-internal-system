"use client";

import { Can } from "@/components/can";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { addProjectMember, apiErrorText, removeProjectMember } from "@/lib/projects-api";
import { PersonSelect } from "@/components/team-pickers";
import type { ProjectDetail } from "@/lib/types";

const ROLES: Record<string, string> = {
  developer: "Developer",
  project_manager: "Project manager",
  designer: "Designer",
  qa: "QA",
  other: "Other",
};

export function ProjectTeam({ project }: { project: ProjectDetail }) {
  const qc = useQueryClient();
  const [adding, setAdding] = useState(false);
  const [user, setUser] = useState("");
  const [role, setRole] = useState("developer");

  const refresh = () => qc.invalidateQueries({ queryKey: ["project", project.id] });

  const add = useMutation({
    mutationFn: () => addProjectMember(project.id, Number(user), role),
    onSuccess: () => {
      refresh();
      setUser("");
      setAdding(false);
    },
  });
  const remove = useMutation({ mutationFn: (id: number) => removeProjectMember(id), onSuccess: refresh });

  return (
    <section className="rounded-card border border-line bg-surface p-5">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-ink">Team</h2>
        {!adding && (
          <Can code="systems.assign_team">
            <button type="button" onClick={() => setAdding(true)} className="text-xs text-blue-600 hover:underline">
              Assign developer
            </button>
          </Can>
        )}
      </div>

      {project.project_members.length === 0 ? (
        <p className="text-sm text-muted">No members assigned yet.</p>
      ) : (
        <ul className="divide-y divide-line">
          {project.project_members.map((m) => (
            <li key={m.id} className="flex items-center justify-between gap-3 py-2 text-sm">
              <span className="font-medium text-ink">{m.user_name}</span>
              <span className="flex items-center gap-2 text-muted">
                {ROLES[m.role] ?? m.role}
                <button
                  type="button"
                  aria-label={`Remove ${m.user_name}`}
                  onClick={() => remove.mutate(m.id)}
                  className="rounded p-0.5 text-gray-400 hover:bg-gray-100 hover:text-red-600"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}

      {(remove.isError || add.isError) && (
        <p className="mt-2 text-xs text-red-600">{apiErrorText(add.error ?? remove.error)}</p>
      )}

      {adding && (
        <div className="mt-3 space-y-2 border-t border-line pt-3">
          <PersonSelect value={user} onChange={setUser} emptyLabel="Select a person" />
          <select
            value={role}
            onChange={(e) => setRole(e.target.value)}
            className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm"
          >
            {Object.entries(ROLES).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={!user || add.isPending}
              onClick={() => add.mutate()}
              className="rounded-md bg-gray-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-gray-800 disabled:opacity-50"
            >
              {add.isPending ? "Adding…" : "Add"}
            </button>
            <button
              type="button"
              onClick={() => setAdding(false)}
              className="rounded-md border border-gray-300 px-3 py-1.5 text-xs text-gray-700 hover:bg-gray-50"
            >
              Cancel
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
