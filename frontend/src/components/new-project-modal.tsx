"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ClientSelect } from "@/components/client-select";
import { SkillPicker } from "@/components/skill-picker";
import { EMPTY_SYSTEM_CHOICE, SystemPicker, systemPayload, type SystemChoice } from "@/components/system-picker";
import { DeveloperPicker, PersonSelect } from "@/components/team-pickers";
import { addProjectMember, apiErrorText, createProject } from "@/lib/projects-api";

const inputClass =
  "w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none";
const labelClass = "mb-1 block text-sm font-medium text-gray-700";

export function NewProjectModal({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [clientId, setClientId] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [requirements, setRequirements] = useState("");
  const [status, setStatus] = useState("planning");
  const [priority, setPriority] = useState("medium");
  const [startDate, setStartDate] = useState(new Date().toISOString().slice(0, 10));
  const [deadline, setDeadline] = useState("");
  const [managerId, setManagerId] = useState("");
  const [developers, setDevelopers] = useState<number[]>([]);
  const [repositoryUrl, setRepositoryUrl] = useState("");
  const [technologies, setTechnologies] = useState<number[]>([]);
  const [systemChoice, setSystemChoice] = useState<SystemChoice>(EMPTY_SYSTEM_CHOICE);
  const [error, setError] = useState("");

  const mutation = useMutation({
    mutationFn: async () => {
      const project = await createProject({
        client: Number(clientId),
        name,
        description: description || undefined,
        requirements: requirements || undefined,
        status,
        priority,
        start_date: startDate || undefined,
        deadline: deadline || undefined,
        project_manager: managerId ? Number(managerId) : undefined,
        repository_url: repositoryUrl || undefined,
        technologies,
        ...systemPayload(systemChoice),
      });
      await Promise.allSettled(developers.map((u) => addProjectMember(project.id, u, "developer")));
      return project;
    },
    onSuccess: (project) => {
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["systems"] });
      router.push(`/dashboard/projects/${project.id}`);
    },
    onError: (e) => setError(apiErrorText(e)),
  });

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4">
      <div
        className="w-full max-w-2xl rounded-lg bg-white p-6 shadow-lg"
        style={{ maxHeight: "90vh", overflowY: "auto" }}
      >
        <h2 className="mb-1 text-lg font-semibold text-gray-900">New Project</h2>
        <p className="mb-4 text-sm text-gray-500">
          Not linked to a sales order. To start a project from an accepted order, use Sales Orders
          instead.
        </p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setError("");
            mutation.mutate();
          }}
          className="space-y-4"
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className={labelClass}>Client</label>
              <ClientSelect value={clientId} onChange={setClientId} />
            </div>
            <div>
              <label className={labelClass}>Project name</label>
              <input required value={name} onChange={(e) => setName(e.target.value)} className={inputClass} />
            </div>
          </div>

          <div>
            <label className={labelClass}>Description</label>
            <textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} className={inputClass} />
          </div>

          <div>
            <label className={labelClass}>Requirements</label>
            <textarea
              rows={3}
              value={requirements}
              onChange={(e) => setRequirements(e.target.value)}
              className={inputClass}
              placeholder="What the project must deliver. Use - for bullets."
            />
          </div>

          <div className="grid gap-4" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))" }}>
            <div>
              <label className={labelClass}>Status</label>
              <select value={status} onChange={(e) => setStatus(e.target.value)} className={inputClass}>
                <option value="planning">Planning</option>
                <option value="active">Active</option>
                <option value="on_hold">On hold</option>
              </select>
            </div>
            <div>
              <label className={labelClass}>Priority</label>
              <select value={priority} onChange={(e) => setPriority(e.target.value)} className={inputClass}>
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>
            <div>
              <label className={labelClass}>Start</label>
              <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className={inputClass} />
            </div>
            <div>
              <label className={labelClass}>Deadline</label>
              <input type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} className={inputClass} />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className={labelClass}>Project manager</label>
              <PersonSelect value={managerId} onChange={setManagerId} />
            </div>
            <div>
              <label className={labelClass}>GitHub repository</label>
              <input
                type="url"
                value={repositoryUrl}
                onChange={(e) => setRepositoryUrl(e.target.value)}
                className={inputClass}
                placeholder="https://github.com/…"
              />
            </div>
          </div>

          <SystemPicker value={systemChoice} onChange={setSystemChoice} />

          <div>
            <label className={labelClass}>Developers</label>
            <DeveloperPicker value={developers} onChange={setDevelopers} />
          </div>

          <div>
            <label className={labelClass}>Technologies</label>
            <SkillPicker value={technologies} onChange={setTechnologies} />
          </div>

          {error && <p className="text-sm text-red-600">{error}</p>}
          <div
            className="flex justify-end gap-2 pt-3"
            style={{ position: "sticky", bottom: -24, background: "#fff", paddingBottom: 24 }}
          >
            <button
              type="button"
              onClick={onClose}
              className="rounded-md border border-gray-300 px-4 py-2 text-sm text-gray-700 hover:bg-gray-100"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={mutation.isPending}
              className="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-800 disabled:opacity-50"
            >
              {mutation.isPending ? "Creating..." : "Create Project"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
