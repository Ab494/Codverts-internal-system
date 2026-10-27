"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Calendar, MessageSquare, Plus, Search } from "lucide-react";
import { fetchProjects } from "@/lib/projects-api";
import { fetchTaskMeta, fetchTasks } from "@/lib/tasks-api";
import { PRIORITY_COLOR, PRIORITY_LABEL, TASK_STATUSES, shortDate } from "@/lib/task-ui";
import { initials } from "@/lib/format";
import { PersonSelect } from "@/components/team-pickers";
import { NewTaskModal } from "@/components/new-task-modal";
import { TaskDrawer } from "@/components/task-drawer";
import type { ProjectTask } from "@/lib/types";

type Scope = "all" | "mine" | "overdue";

const SELECT = "rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900";

function TaskCard({ task, onOpen }: { task: ProjectTask; onOpen: () => void }) {
  return (
    <button
      type="button"
      onClick={onOpen}
      className="block w-full rounded-card border border-line bg-surface p-3 text-left shadow-sm transition-shadow hover:shadow-md"
      style={{ borderLeft: `4px solid ${PRIORITY_COLOR[task.priority]}` }}
      title={`${PRIORITY_LABEL[task.priority]} priority`}
    >
      <p className="text-sm font-medium text-ink">{task.title}</p>
      <p className="mt-0.5 truncate text-xs text-muted">{task.project_name}</p>
      <div className="mt-3 h-1.5 w-full rounded-full bg-gray-100">
        <div className="h-1.5 rounded-full bg-green-500" style={{ width: `${task.progress}%` }} />
      </div>
      <div className="mt-3 flex items-center justify-between text-xs">
        <span className={`flex items-center gap-1 ${task.is_overdue ? "font-medium text-red-600" : "text-muted"}`}>
          <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
          {task.due_date ? `${task.is_overdue ? "Overdue · " : ""}${shortDate(task.due_date)}` : "No due date"}
        </span>
        <span className="flex items-center gap-2">
          {task.comment_count > 0 && (
            <span className="flex items-center gap-1 text-muted">
              <MessageSquare className="h-3.5 w-3.5" aria-hidden="true" />
              {task.comment_count}
            </span>
          )}
          <span
            title={task.assignee_name || "Unassigned"}
            className="flex h-6 w-6 items-center justify-center rounded-full bg-ink text-white"
            style={{ fontSize: 10, fontWeight: 600 }}
          >
            {task.assignee_name ? initials(task.assignee_name) : "?"}
          </span>
        </span>
      </div>
    </button>
  );
}

export default function TasksPage() {
  const [search, setSearch] = useState("");
  const [project, setProject] = useState("");
  const [assignee, setAssignee] = useState("");
  const [scope, setScope] = useState<Scope>("all");
  const [openId, setOpenId] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);

  const filters = useMemo(
    () => ({ project, assignee, mine: scope === "mine", overdue: scope === "overdue" }),
    [project, assignee, scope],
  );

  const { data: tasks, isLoading, isError } = useQuery({
    queryKey: ["tasks", filters],
    queryFn: () => fetchTasks(filters),
  });
  const { data: meta } = useQuery({ queryKey: ["tasks-meta"], queryFn: fetchTaskMeta });
  const { data: projects } = useQuery({ queryKey: ["projects-filter"], queryFn: () => fetchProjects() });

  const visible = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!tasks) return [];
    return q ? tasks.filter((t) => `${t.title} ${t.project_name}`.toLowerCase().includes(q)) : tasks;
  }, [tasks, search]);

  return (
    <div className="space-y-5 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink">Tasks</h1>
          <p className="mt-1 text-sm text-muted">
            {tasks ? `${visible.length} task${visible.length === 1 ? "" : "s"}` : "Loading…"}
          </p>
        </div>
        {meta?.can_create && (
          <button
            type="button"
            onClick={() => setCreating(true)}
            className="flex items-center gap-1.5 rounded-control bg-ink px-3 py-2 text-sm font-medium text-white hover:opacity-90"
          >
            <Plus className="h-4 w-4" aria-hidden="true" /> New task
          </button>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-gray-400" aria-hidden="true" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search tasks…"
            className={`${SELECT} pl-9`}
          />
        </div>
        <select value={project} onChange={(e) => setProject(e.target.value)} className={SELECT}>
          <option value="">All projects</option>
          {projects?.results.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        <div style={{ minWidth: 190 }}>
          <PersonSelect value={assignee} onChange={setAssignee} emptyLabel="Anyone" />
        </div>
        <div className="flex overflow-hidden rounded-md border border-gray-300">
          {(
            [
              ["all", "All"],
              ["mine", "My tasks"],
              ["overdue", "Overdue"],
            ] as [Scope, string][]
          ).map(([k, label]) => (
            <button
              key={k}
              type="button"
              onClick={() => setScope(k)}
              aria-pressed={scope === k}
              className={`px-3 py-2 text-sm ${scope === k ? "bg-gray-900 text-white" : "bg-white text-gray-700 hover:bg-gray-50"}`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {isError && <p className="text-sm text-red-600">Could not load tasks. Try refreshing.</p>}
      {isLoading && <p className="text-sm text-muted">Loading tasks…</p>}
      {tasks && visible.length === 0 && (
        <p className="rounded-card border border-line bg-surface p-6 text-sm text-muted">
          {tasks.length === 0 ? "No tasks match these filters." : "No tasks match your search."}
        </p>
      )}

      {tasks && visible.length > 0 && (
        <div
          style={{ display: "grid", gridTemplateColumns: "repeat(5, minmax(250px, 1fr))", gap: 16, overflowX: "auto", paddingBottom: 8 }}
        >
          {TASK_STATUSES.map((col) => {
            const items = visible.filter((t) => t.status === col.key);
            return (
              <section key={col.key} className="rounded-card bg-gray-100 p-3">
                <header className="mb-3 flex items-center justify-between">
                  <span className="flex items-center gap-2 text-sm font-semibold text-ink">
                    <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ backgroundColor: col.color }} />
                    {col.label}
                  </span>
                  <span className="rounded-full bg-white px-2 py-0.5 text-xs text-muted">{items.length}</span>
                </header>
                <div className="space-y-3">
                  {items.map((t) => (
                    <TaskCard key={t.id} task={t} onOpen={() => setOpenId(t.id)} />
                  ))}
                  {items.length === 0 && <p className="py-4 text-center text-xs text-muted">Nothing here</p>}
                </div>
              </section>
            );
          })}
        </div>
      )}

      {creating && <NewTaskModal onClose={() => setCreating(false)} onCreated={(id) => setOpenId(id)} />}
      {openId !== null && <TaskDrawer taskId={openId} onClose={() => setOpenId(null)} />}
    </div>
  );
}
