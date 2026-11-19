"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2, X } from "lucide-react";
import { apiErrorText } from "@/lib/projects-api";
import { addTaskComment, deleteTask, fetchTask, fetchTaskComments, updateTask } from "@/lib/tasks-api";
import { COMMENT_KINDS, PRIORITY_LABEL, STATUS_COLOR, TASK_STATUSES, shortDate } from "@/lib/task-ui";
import { PersonSelect } from "@/components/team-pickers";
import type { ProjectTask } from "@/lib/types";

const INPUT = "mt-1 w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 disabled:bg-gray-50 disabled:text-gray-500";
const BTN = "rounded-md bg-gray-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-gray-800 disabled:opacity-50";

function useRefresh() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: ["tasks"] });
    qc.invalidateQueries({ queryKey: ["project-tasks"] });
    qc.invalidateQueries({ queryKey: ["task"] });
    qc.invalidateQueries({ queryKey: ["task-comments"] });
    qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
  };
}

function Comments({ taskId }: { taskId: number }) {
  const refresh = useRefresh();
  const [kind, setKind] = useState("comment");
  const [body, setBody] = useState("");
  const { data: comments, isLoading } = useQuery({
    queryKey: ["task-comments", taskId],
    queryFn: () => fetchTaskComments(taskId),
  });
  const post = useMutation({
    mutationFn: () => addTaskComment(taskId, kind, body),
    onSuccess: () => {
      setBody("");
      setKind("comment");
      refresh();
    },
  });

  return (
    <div>
      <h3 className="mb-3 text-sm font-semibold text-gray-900">Comments, blockers and solutions</h3>
      {isLoading && <p className="text-sm text-gray-400">Loading…</p>}
      {comments && comments.length === 0 && <p className="text-sm text-gray-400">Nothing yet.</p>}
      <ul className="space-y-3">
        {comments?.map((c) => {
          const k = COMMENT_KINDS[c.kind] ?? COMMENT_KINDS.comment;
          return (
            <li key={c.id} className="rounded-md border border-gray-200 p-3 text-sm">
              <div className="mb-1 flex items-center justify-between gap-2">
                <span className="flex items-center gap-2">
                  <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${k.style}`}>{k.label}</span>
                  <span className="font-medium text-gray-900">{c.author_name || "Unknown"}</span>
                </span>
                <span className="text-xs text-gray-400">{new Date(c.created_at).toLocaleString()}</span>
              </div>
              <p className="whitespace-pre-wrap text-gray-700">{c.body}</p>
            </li>
          );
        })}
      </ul>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (body.trim()) post.mutate();
        }}
        className="mt-4 space-y-2"
      >
        <select value={kind} onChange={(e) => setKind(e.target.value)} className={INPUT}>
          {Object.entries(COMMENT_KINDS).map(([k, v]) => (
            <option key={k} value={k}>
              {v.label}
            </option>
          ))}
        </select>
        <textarea
          rows={3}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          className={INPUT}
          placeholder={kind === "blocker" ? "What is blocking this task?" : kind === "solution" ? "How was it solved?" : "Write a comment…"}
        />
        {kind === "blocker" && <p className="text-xs text-gray-500">Posting a blocker marks the task as Blocked.</p>}
        {kind === "solution" && <p className="text-xs text-gray-500">A solution on a blocked task moves it back to In progress.</p>}
        {post.isError && <p className="text-xs text-red-600">{apiErrorText(post.error)}</p>}
        <button type="submit" className={BTN} disabled={!body.trim() || post.isPending}>
          {post.isPending ? "Posting…" : "Post"}
        </button>
      </form>
    </div>
  );
}

function TaskDetail({ task, onClose }: { task: ProjectTask; onClose: () => void }) {
  const qc = useQueryClient();
  const refresh = useRefresh();
  const [title, setTitle] = useState(task.title);
  const [description, setDescription] = useState(task.description);
  const [assignee, setAssignee] = useState(task.assignee ? String(task.assignee) : "");
  const [priority, setPriority] = useState<string>(task.priority);
  const [due, setDue] = useState(task.due_date ?? "");
  const [status, setStatus] = useState<string>(task.status);
  const [progress, setProgress] = useState(task.progress);

  function changes() {
    const c: Record<string, unknown> = {};
    if (task.can_edit) {
      if (title !== task.title) c.title = title;
      if (description !== task.description) c.description = description;
      const a = assignee ? Number(assignee) : null;
      if (a !== task.assignee) c.assignee = a;
      if (priority !== task.priority) c.priority = priority;
      const d = due || null;
      if (d !== task.due_date) c.due_date = d;
    }
    if (task.can_update_status) {
      if (status !== task.status) c.status = status;
      if (progress !== task.progress) c.progress = progress;
    }
    return c;
  }
  const pending = changes();
  const dirty = Object.keys(pending).length > 0;

  const save = useMutation({ mutationFn: () => updateTask(task.id, pending), onSuccess: refresh });
  const remove = useMutation({
    mutationFn: () => deleteTask(task.id),
    onSuccess: () => {
      qc.removeQueries({ queryKey: ["task", task.id] });
      refresh();
      onClose();
    },
  });

  return (
    <div className="space-y-6 p-6 text-sm">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          {task.can_edit ? (
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full rounded-md border border-transparent px-1 py-1 text-lg font-semibold text-gray-900 hover:border-gray-300 focus:border-gray-900 focus:outline-none"
            />
          ) : (
            <h2 className="text-lg font-semibold text-gray-900">{task.title}</h2>
          )}
          <p className="mt-1 text-xs text-gray-500">{task.project_name || "No project"}</p>
          {task.source_meeting ? (
            <Link
              href={`/dashboard/meetings/${task.source_meeting}`}
              className="mt-1 inline-block text-xs font-medium text-brand-700 hover:underline"
            >
              From meeting: {task.source_meeting_title || "View meeting"}
            </Link>
          ) : null}
        </div>
        <button type="button" onClick={onClose} aria-label="Close" className="rounded p-1 text-gray-500 hover:bg-gray-100">
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <label>
          <span className="text-gray-600">Status</span>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            disabled={!task.can_update_status}
            className={INPUT}
            style={{ borderLeft: `4px solid ${STATUS_COLOR[status]}` }}
          >
            {TASK_STATUSES.map((s) => (
              <option key={s.key} value={s.key}>
                {s.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span className="text-gray-600">Priority</span>
          <select value={priority} onChange={(e) => setPriority(e.target.value)} disabled={!task.can_edit} className={INPUT}>
            {Object.entries(PRIORITY_LABEL).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <div>
          <span className="text-gray-600">Assignee</span>
          {task.can_edit ? (
            <PersonSelect value={assignee} onChange={setAssignee} />
          ) : (
            <p className="mt-2 font-medium text-gray-900">{task.assignee_name || "Unassigned"}</p>
          )}
        </div>
        <label>
          <span className="text-gray-600">Due date</span>
          <input type="date" value={due} onChange={(e) => setDue(e.target.value)} disabled={!task.can_edit} className={INPUT} />
          {task.is_overdue && <span className="mt-1 block text-xs font-medium text-red-600">Overdue</span>}
        </label>
      </div>

      <div>
        <div className="flex items-center justify-between">
          <span className="text-gray-600">Progress</span>
          <span className="font-medium text-gray-900">{progress}%</span>
        </div>
        <input
          type="range"
          min={0}
          max={100}
          step={5}
          value={progress}
          onChange={(e) => setProgress(Number(e.target.value))}
          disabled={!task.can_update_status}
          className="mt-2 w-full"
        />
      </div>

      <label className="block">
        <span className="text-gray-600">Description</span>
        <textarea
          rows={4}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          disabled={!task.can_edit}
          className={INPUT}
        />
      </label>

      {(save.isError || remove.isError) && <p className="text-xs text-red-600">{apiErrorText(save.error ?? remove.error)}</p>}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <button type="button" className={BTN} disabled={!dirty || save.isPending} onClick={() => save.mutate()}>
            {save.isPending ? "Saving…" : "Save changes"}
          </button>
          {task.completed_at && <span className="text-xs text-gray-500">Completed {shortDate(task.completed_at)}</span>}
        </div>
        {task.can_edit && (
          <button
            type="button"
            onClick={() => {
              if (window.confirm(`Delete the task "${task.title}"? Its comments are deleted too.`)) remove.mutate();
            }}
            className="flex items-center gap-1 text-xs text-gray-500 hover:text-red-600"
          >
            <Trash2 className="h-3.5 w-3.5" /> Delete
          </button>
        )}
      </div>

      <div className="border-t border-gray-200 pt-6">
        <Comments taskId={task.id} />
      </div>
    </div>
  );
}

export function TaskDrawer({ taskId, onClose }: { taskId: number; onClose: () => void }) {
  const { data: task, isLoading, isError } = useQuery({ queryKey: ["task", taskId], queryFn: () => fetchTask(taskId) });

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-50">
      <div className="absolute inset-0 bg-black/30" onClick={onClose} />
      <aside
        className="absolute bg-white shadow-xl"
        style={{ top: 0, right: 0, bottom: 0, width: "min(540px, 100%)", overflowY: "auto" }}
      >
        {isLoading && <p className="p-6 text-sm text-gray-500">Loading…</p>}
        {isError && <p className="p-6 text-sm text-red-600">Could not load this task.</p>}
        {task && <TaskDetail key={task.updated_at} task={task} onClose={onClose} />}
      </aside>
    </div>
  );
}
