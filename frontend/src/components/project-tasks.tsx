"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { fetchTaskMeta, fetchTasks } from "@/lib/tasks-api";
import { STATUS_COLOR, STATUS_LABEL, shortDate } from "@/lib/task-ui";
import { NewTaskModal } from "@/components/new-task-modal";
import { TaskDrawer } from "@/components/task-drawer";

export function ProjectTasks({ projectId }: { projectId: number }) {
  const [creating, setCreating] = useState(false);
  const [openId, setOpenId] = useState<number | null>(null);

  const { data: tasks, isLoading, isError } = useQuery({
    queryKey: ["project-tasks", projectId],
    queryFn: () => fetchTasks({ project: String(projectId) }),
  });
  const { data: meta } = useQuery({ queryKey: ["tasks-meta"], queryFn: fetchTaskMeta });

  const done = tasks?.filter((t) => t.status === "done").length ?? 0;
  const total = tasks?.length ?? 0;
  const overdue = tasks?.filter((t) => t.is_overdue).length ?? 0;

  return (
    <div className="rounded-card border border-line bg-surface p-5 text-sm">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="font-semibold text-gray-900">Tasks</h2>
        <div className="flex items-center gap-4 text-xs">
          <Link href="/dashboard/tasks" className="text-blue-600 hover:underline">
            Open board
          </Link>
          {meta?.can_create && (
            <button type="button" onClick={() => setCreating(true)} className="text-blue-600 hover:underline">
              New task
            </button>
          )}
        </div>
      </div>

      {isLoading && <p className="text-gray-400">Loading…</p>}
      {isError && <p className="text-red-600">Could not load tasks.</p>}
      {tasks && total === 0 && <p className="text-gray-400">No tasks yet.</p>}

      {tasks && total > 0 && (
        <>
          <p className="mb-3 text-xs text-gray-500">
            {done} of {total} done{overdue > 0 ? ` · ${overdue} overdue` : ""}
          </p>
          <ul className="divide-y divide-line">
            {tasks.map((t) => (
              <li key={t.id}>
                <button
                  type="button"
                  onClick={() => setOpenId(t.id)}
                  className="flex w-full items-center justify-between gap-3 py-2 text-left hover:bg-gray-50"
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <span
                      className="inline-block h-2.5 w-2.5 shrink-0 rounded-full"
                      style={{ backgroundColor: STATUS_COLOR[t.status] }}
                      title={STATUS_LABEL[t.status]}
                    />
                    <span className={`truncate font-medium ${t.status === "done" ? "text-gray-400 line-through" : "text-gray-900"}`}>
                      {t.title}
                    </span>
                  </span>
                  <span className="shrink-0 text-xs text-gray-500">
                    {t.assignee_name || "Unassigned"}
                    {t.due_date ? (
                      <span className={t.is_overdue ? " font-medium text-red-600" : ""}> · {shortDate(t.due_date)}</span>
                    ) : null}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}

      {creating && <NewTaskModal projectId={projectId} onClose={() => setCreating(false)} onCreated={(id) => setOpenId(id)} />}
      {openId !== null && <TaskDrawer taskId={openId} onClose={() => setOpenId(null)} />}
    </div>
  );
}
