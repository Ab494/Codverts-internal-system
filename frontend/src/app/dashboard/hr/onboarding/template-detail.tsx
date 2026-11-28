"use client";

import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, BarChart3, CalendarDays, ClipboardCheck, Copy, Info, Layers, MoreHorizontal, Pencil, Plus, Users } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { apiClient } from "@/lib/api-client";
import { firstError } from "@/lib/errors";
import { formatDate, initials } from "@/lib/format";
import { TemplateCategory } from "./template-category";

type Item = { title: string; required: boolean };
export type Template = {
  id: number;
  name: string;
  description: string;
  category: string;
  department: number | null;
  department_name: string;
  created_at: string | null;
  updated_at: string | null;
  items: Item[];
  is_active: boolean;
  assigned: number;
};
type Detail = Template & {
  completed: number;
  recent_assignments: { id: number; name: string; tasks: number; done: number; complete: boolean }[];
};
type Editor = "edit" | "duplicate" | "task";
const path = "/people/onboarding/";

export function TemplateDetail({ id, initialEditor, onBack, onAssign, onAssignments, onDuplicate }: {
  id: number;
  initialEditor?: "edit" | "duplicate";
  onBack: () => void;
  onAssign: (id: number) => void;
  onAssignments: () => void;
  onDuplicate: (id: number) => void;
}) {
  const client = useQueryClient();
  const [editor, setEditor] = useState<Editor | undefined>(initialEditor);
  const [editingTask, setEditingTask] = useState<number>();
  const detail = useQuery({
    queryKey: ["onboarding", "template", id],
    queryFn: async ({ signal }) => (await apiClient.get<Detail>(`${path}templates/${id}/`, { signal })).data,
  });
  const departments = useQuery({
    queryKey: ["onboarding", "departments"],
    queryFn: async ({ signal }) => (await apiClient.get<{ id: number; name: string }[]>(path + "departments/", { signal })).data,
    enabled: editor === "edit" || editor === "duplicate",
  });
  const save = useMutation({
    mutationFn: async ({ values, duplicate }: {
      values: Partial<Template>;
      duplicate?: boolean;
    }) => duplicate
      ? (await apiClient.post<Template>(path + "templates/", values)).data
      : (await apiClient.patch<Detail>(`${path}templates/${id}/`, values)).data,
    onSuccess: async (result) => {
      setEditor(undefined);
      if (result.id !== id) onDuplicate(result.id);
      else client.setQueryData(["onboarding", "template", id], result);
      await client.invalidateQueries({ queryKey: ["onboarding"] });
    },
  });

  if (detail.isPending) return <p role="status">Loading template…</p>;
  if (detail.isError) return <p role="alert">Couldn’t load the template. <Button onClick={onBack}>Back to templates</Button></p>;

  const template = detail.data;
  const appliesTo = template.department_name || "All Departments";
  const rate = template.assigned ? Math.round(100 * template.completed / template.assigned) : 0;
  const summary = [
    { icon: ClipboardCheck, value: template.items.length, label: "Tasks", color: "bg-teal-100 text-teal-800" },
    { icon: Layers, value: template.category, label: "Category", color: "bg-indigo-100 text-indigo-800" },
    { icon: Users, value: appliesTo, label: "Applies to", color: "bg-sky-100 text-sky-900" },
    { icon: CalendarDays, value: template.created_at ? `Created ${formatDate(template.created_at)}` : "Creation date unavailable",
      label: template.updated_at ? `Last updated ${formatDate(template.updated_at)}` : "Last update unavailable", color: "bg-violet-100 text-violet-800" },
  ];

  function open(mode: Editor, index?: number) {
    save.reset();
    setEditor(mode);
    setEditingTask(index);
  }

  function replaceItems(items: Item[]) {
    save.mutate({ values: { items } });
  }

  function move(index: number, offset: number) {
    const items = [...template.items];
    [items[index], items[index + offset]] = [items[index + offset], items[index]];
    replaceItems(items);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (editor === "task") {
      const items = [...template.items];
      const item = { title: String(form.get("title")).trim(), required: form.has("required") };
      if (editingTask === undefined) items.push(item);
      else items[editingTask] = item;
      replaceItems(items);
      return;
    }
    save.mutate({
      duplicate: editor === "duplicate",
      values: {
        name: String(form.get("name")).trim(),
        category: String(form.get("category")).trim(),
        description: String(form.get("description")).trim(),
        department: Number(form.get("department")) || null,
        ...(editor === "duplicate" ? { items: template.items } : {}),
      },
    });
  }

  return (
    <section aria-label="Onboarding template" className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Button variant="ghost" aria-label="Back to templates" onClick={onBack}><ArrowLeft size={18} /></Button>
          <span className="rounded-xl bg-sky-100 p-3 text-blue-700"><Layers size={23} /></span>
          <div>
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="text-xl font-bold text-ink">{template.name}</h1>
              <span className="rounded-full bg-teal-100 px-2.5 py-0.5 text-xs font-medium text-teal-900">Template</span>
            </div>
            {template.description && <p className="mt-1 text-sm text-muted">{template.description}</p>}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => open("duplicate")}><Copy size={15} /> Duplicate</Button>
          <Button variant="secondary" onClick={() => open("edit")}><Pencil size={15} /> Edit</Button>
          <Button className="bg-cyan-800 text-white hover:bg-cyan-900" onClick={() => onAssign(id)}><Users size={16} /> Assign template</Button>
        </div>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {summary.map(({ icon: Icon, value, label, color }) => (
          <Card key={label} className="flex items-center gap-3 p-3 shadow-none">
            <span className={`rounded-lg p-2.5 ${color}`}><Icon size={21} /></span>
            <div><p className="text-sm font-semibold">{value}</p><p className="text-xs text-muted">{label}</p></div>
          </Card>
        ))}
      </div>
      {save.isError && !editor && <p role="alert" className="text-sm text-red-700">{firstError(save.error)}</p>}
      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.75fr)_minmax(0,1fr)]">
        <Card className="min-w-0 p-4">
          <header className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <h2 className="flex items-center gap-2 font-semibold"><ClipboardCheck size={18} className="text-cyan-800" /> Checklist tasks ({template.items.length})</h2>
            <Button size="sm" className="bg-cyan-800 text-white hover:bg-cyan-900" disabled={save.isPending || template.items.length >= 50} onClick={() => open("task")}><Plus size={16} /> Add task</Button>
          </header>
          <table className="w-full text-left text-sm">
            <thead className="bg-gray-100 text-xs text-ink">
              <tr><th className="px-2 py-2">#</th><th className="px-2 py-2">Task</th><th className="px-2 py-2 text-center">Required</th><th><span className="sr-only">Actions</span></th></tr>
            </thead>
            <tbody className="divide-y divide-line">
              {template.items.map((item, index) => (
                <tr key={index}>
                  <td className="px-2 py-1.5"><span className="rounded-md bg-gray-100 px-2 text-xs">{index + 1}</span></td>
                  <td className="px-2 py-1.5 break-words">{item.title}</td>
                  <td className="px-2 py-1.5 text-center">
                    <button type="button" role="switch" aria-label={`Required: ${item.title}`} aria-checked={item.required}
                      disabled={save.isPending}
                      className={`inline-flex w-8 rounded-full p-0.5 ${item.required ? "justify-end bg-cyan-800" : "justify-start bg-gray-400"}`}
                      onClick={() => replaceItems(template.items.map((task, position) => position === index ? { ...task, required: !item.required } : task))}>
                      <span className="size-3 rounded-full bg-white" />
                    </button>
                  </td>
                  <td className="px-1 text-right">
                    <details className="relative inline-block">
                      <summary className="flex cursor-pointer list-none rounded p-1 hover:bg-gray-100" aria-label={`Actions for ${item.title}`}><MoreHorizontal size={17} /></summary>
                      <div className="absolute right-0 z-10 grid min-w-32 gap-1 rounded-lg border border-line bg-surface p-2 shadow-lg">
                        <Button variant="ghost" size="sm" disabled={save.isPending} onClick={() => open("task", index)}>Edit task</Button>
                        <Button variant="ghost" size="sm" disabled={save.isPending || index === 0} onClick={() => move(index, -1)}><ArrowUp size={14} /> Move up</Button>
                        <Button variant="ghost" size="sm" disabled={save.isPending || index === template.items.length - 1} onClick={() => move(index, 1)}><ArrowDown size={14} /> Move down</Button>
                        <Button variant="ghost" size="sm" disabled={save.isPending || template.items.length === 1} onClick={() => replaceItems(template.items.filter((_, position) => position !== index))}>Remove task</Button>
                      </div>
                    </details>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <div className="space-y-4">
          <Card className="p-4">
            <h2 className="mb-3 flex items-center gap-2 font-semibold"><Info size={17} /> Template details</h2>
            <dl className="grid grid-cols-[auto_1fr] gap-x-5 gap-y-2 text-sm">
              <dt className="text-muted">Name</dt><dd>{template.name}</dd>
              <dt className="text-muted">Category</dt><dd><TemplateCategory category={template.category} /></dd>
              <dt className="text-muted">Applies to</dt><dd>{appliesTo}</dd>
              <dt className="text-muted">Description</dt><dd>{template.description || "—"}</dd>
            </dl>
          </Card>
          <Card className="p-4">
            <h2 className="mb-3 flex items-center gap-2 font-semibold"><BarChart3 size={17} /> Usage</h2>
            <dl className="grid grid-cols-3 divide-x divide-line text-sm">
              <div className="pr-2"><dt className="text-muted">Assigned</dt><dd className="text-lg font-bold">{template.assigned}</dd></div>
              <div className="px-2"><dt className="text-muted">Completed</dt><dd className="text-lg font-bold">{template.completed}</dd></div>
              <div className="pl-2"><dt className="text-muted">Completion rate</dt><dd className="mt-1 inline-block rounded-full bg-green-100 px-2 font-semibold text-green-900">{rate}%</dd></div>
            </dl>
          </Card>
          <Card className="p-4">
            <h2 className="mb-2 flex items-center gap-2 font-semibold"><Users size={17} /> Recent assignments</h2>
            {template.recent_assignments.length === 0 && <p className="py-2 text-sm text-muted">This template hasn’t been assigned yet.</p>}
            <ul className="divide-y divide-line">
              {template.recent_assignments.map((item) => (
                <li key={item.id} className="flex flex-wrap items-center gap-2 py-2 text-sm">
                  <span className="rounded-full bg-violet-100 p-2 text-xs">{initials(item.name)}</span>
                  <div className="min-w-0 flex-1"><p className="font-semibold">{item.name}</p><p className="text-xs text-muted">Onboarding · {item.done} of {item.tasks} complete</p></div>
                  <span className={`rounded-full px-2 py-0.5 text-xs ${item.complete ? "bg-green-100 text-green-900" : "bg-sky-100 text-blue-900"}`}>{item.complete ? "Completed" : "In progress"}</span>
                </li>
              ))}
            </ul>
            <button type="button" className="mt-3 flex items-center gap-2 text-sm font-medium text-cyan-800 hover:underline" onClick={onAssignments}>View all assignments <ArrowRight size={15} /></button>
          </Card>
        </div>
      </div>
      {editor && (
        <Modal title={editor === "task" ? editingTask === undefined ? "Add task" : "Edit task" : editor === "edit" ? "Edit template" : "Duplicate template"}
          onClose={() => { if (!save.isPending) setEditor(undefined); }}>
          <form className="space-y-4" onSubmit={submit}>
            {editor === "task" ? (
              <>
                <label className="block text-sm">Task title<Input name="title" required maxLength={150} defaultValue={editingTask === undefined ? "" : template.items[editingTask].title} /></label>
                <label className="flex items-center gap-2 text-sm"><input name="required" type="checkbox" defaultChecked={editingTask === undefined || template.items[editingTask].required} /> Required</label>
              </>
            ) : (
              <>
                <label className="block text-sm">Template name<Input name="name" required maxLength={150} defaultValue={editor === "duplicate" ? template.name.slice(0, 143) + " (copy)" : template.name} /></label>
                <label className="block text-sm">Category<Input name="category" required maxLength={80} defaultValue={template.category} /></label>
                <label className="block text-sm">Description<Textarea name="description" maxLength={1000} defaultValue={template.description} /></label>
                <div><label htmlFor="template-department" className="block text-sm">Applies to</label>
                  <Select id="template-department" name="department" key={departments.isSuccess ? "loaded" : "loading"} defaultValue={template.department ?? ""}>
                    <option value="">All Departments</option>
                    {departments.data?.map((dept) => <option key={dept.id} value={dept.id}>{dept.name}</option>)}
                  </Select>
                </div>
                {departments.isError && <p role="alert">Couldn’t load departments.</p>}
              </>
            )}
            {save.isError && <p role="alert" className="text-sm text-red-700">{firstError(save.error)}</p>}
            <Button type="submit" disabled={save.isPending || (editor !== "task" && !departments.isSuccess)}>{save.isPending ? "Saving…" : "Save"}</Button>
          </form>
        </Modal>
      )}
    </section>
  );
}
