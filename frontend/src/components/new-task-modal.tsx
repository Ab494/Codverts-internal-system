"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiErrorText, fetchProject, fetchProjects } from "@/lib/projects-api";
import { createTask, fetchPhases } from "@/lib/tasks-api";
import { fetchSystemModules } from "@/lib/systems-api";
import { PRIORITY_LABEL } from "@/lib/task-ui";
import { PersonSelect } from "@/components/team-pickers";

const INPUT = "mt-1 w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none";

export function NewTaskModal({
  projectId,
  onClose,
  onCreated,
}: {
  projectId?: number;
  onClose: () => void;
  onCreated?: (id: number) => void;
}) {
  const qc = useQueryClient();
  const [project, setProject] = useState(projectId ? String(projectId) : "");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [assignee, setAssignee] = useState("");
  const [priority, setPriority] = useState("medium");
  const [due, setDue] = useState("");
  const [phase, setPhase] = useState("");
  const [module, setModule] = useState("");

  const { data: projects } = useQuery({
    queryKey: ["projects-filter"],
    queryFn: () => fetchProjects(),
    enabled: !projectId,
  });

  const projectId_ = project ? Number(project) : null;
  const { data: projectDetail } = useQuery({
    queryKey: ["project", projectId_],
    queryFn: () => fetchProject(projectId_!),
    enabled: projectId_ !== null,
  });
  const systemId = projectDetail?.system ?? null;
  const { data: phases } = useQuery({
    queryKey: ["phases", projectId_],
    queryFn: () => fetchPhases(projectId_!),
    enabled: projectId_ !== null,
  });
  const { data: modules } = useQuery({
    queryKey: ["system-modules", systemId],
    queryFn: () => fetchSystemModules(systemId!),
    enabled: systemId !== null,
  });

  const create = useMutation({
    mutationFn: () =>
      createTask({
        project: Number(project),
        title,
        description,
        assignee: assignee ? Number(assignee) : null,
        priority,
        due_date: due || null,
        phase: phase ? Number(phase) : null,
        module: module ? Number(module) : null,
      }),
    onSuccess: (task) => {
      qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.invalidateQueries({ queryKey: ["project-tasks"] });
      onCreated?.(task.id);
      onClose();
    },
  });

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4">
      <div className="w-full max-w-lg rounded-lg bg-white p-6 shadow-lg" style={{ maxHeight: "90vh", overflowY: "auto" }}>
        <h2 className="mb-4 text-lg font-semibold text-gray-900">New task</h2>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            create.mutate();
          }}
          className="space-y-3 text-sm"
        >
          {!projectId && (
            <label className="block">
              <span className="text-gray-600">Project</span>
              <select
                required
                value={project}
                onChange={(e) => {
                  setProject(e.target.value);
                  setPhase("");
                  setModule("");
                }}
                className={INPUT}
              >
                <option value="">Select a project</option>
                {projects?.results.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="block">
            <span className="text-gray-600">Title</span>
            <input required value={title} onChange={(e) => setTitle(e.target.value)} className={INPUT} />
          </label>
          <label className="block">
            <span className="text-gray-600">Description</span>
            <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} className={INPUT} />
          </label>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="block">
              <span className="text-gray-600">Assign to</span>
              <PersonSelect value={assignee} onChange={setAssignee} />
            </label>
            <label className="block">
              <span className="text-gray-600">Priority</span>
              <select value={priority} onChange={(e) => setPriority(e.target.value)} className={INPUT}>
                {Object.entries(PRIORITY_LABEL).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="text-gray-600">Due date</span>
              <input type="date" value={due} onChange={(e) => setDue(e.target.value)} className={INPUT} />
            </label>
          </div>
          {project && (
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block">
                <span className="text-gray-600">Phase</span>
                <select value={phase} onChange={(e) => setPhase(e.target.value)} className={INPUT}>
                  <option value="">{phases && phases.length === 0 ? "No phases yet" : "No phase"}</option>
                  {phases?.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block">
                <span className="text-gray-600">Module</span>
                <select
                  value={module}
                  onChange={(e) => setModule(e.target.value)}
                  disabled={systemId === null}
                  className={INPUT}
                >
                  <option value="">
                    {systemId === null ? "Link the project to a system first" : modules && modules.results.length === 0 ? "No modules yet" : "No module"}
                  </option>
                  {modules?.results.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          )}
          {create.isError && <p className="text-xs text-red-600">{apiErrorText(create.error)}</p>}
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="rounded-md border border-gray-300 px-4 py-2 text-sm text-gray-700 hover:bg-gray-100">
              Cancel
            </button>
            <button
              type="submit"
              disabled={create.isPending || !project}
              className="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-800 disabled:opacity-50"
            >
              {create.isPending ? "Creating…" : "Create task"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
