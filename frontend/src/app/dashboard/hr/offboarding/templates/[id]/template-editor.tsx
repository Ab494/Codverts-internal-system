"use client";

import { useRef, useState, type FormEvent } from "react";
import { ArrowDown, ArrowUp, ChevronDown, Plus } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { groups, type Group, type Template, type TemplateItem } from "../../types";

type Draft = TemplateItem & { key: number };
type TaskEditor = { key?: number; item: TemplateItem };
const departments = Object.keys(groups) as Group[];
const maxTasks = 50;

export function TemplateEditor({ template, pending, error, onSave, onCancel }: {
  template: Template;
  pending: boolean;
  error?: string;
  onSave: (values: { name: string; items: TemplateItem[] }) => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState(template.name);
  const [items, setItems] = useState<Draft[]>(() => template.items.map((item, key) => ({ ...item, key })));
  const [editor, setEditor] = useState<TaskEditor>();
  const nextKey = useRef(template.items.length);
  const firstDepartment = template.items[0]?.group ?? "hr";

  function update(key: number, values: Partial<TemplateItem>) {
    setItems((current) => current.map((item) => item.key === key ? { ...item, ...values } : item));
  }

  function move(key: number, otherKey: number) {
    setItems((current) => {
      const from = current.findIndex((item) => item.key === key);
      const to = current.findIndex((item) => item.key === otherKey);
      const next = [...current];
      [next[from], next[to]] = [next[to], next[from]];
      return next;
    });
  }

  function saveTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editor) return;
    const form = new FormData(event.currentTarget);
    const title = String(form.get("title") ?? "").trim();
    if (!title) {
      const input = event.currentTarget.elements.namedItem("title");
      if (input instanceof HTMLInputElement) {
        input.setCustomValidity("Enter a task name.");
        input.reportValidity();
      }
      return;
    }
    const item = { title, group: form.get("group") as Group, required: form.has("required") };
    if (editor.key === undefined) {
      const key = nextKey.current++;
      setItems((current) => [...current, { ...item, key }]);
    } else {
      update(editor.key, item);
    }
    setEditor(undefined);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending || editor || !name.trim() || !items.length) return;
    onSave({ name: name.trim(), items: items.map(({ title, group, required }) => ({ title, group, required })) });
  }

  return (
    <>
      <form className="space-y-3" onSubmit={submit}>
        <div className="sticky top-0 z-10 flex flex-wrap items-start justify-between gap-2 border-b border-line bg-surface pb-3">
          <div>
            <h2 className="font-semibold">Edit template</h2>
            <p className="text-sm text-muted">Changes apply to new assignments. Existing exit checklists keep their tasks.</p>
          </div>
          <div className="flex gap-2">
            <Button variant="secondary" disabled={pending} onClick={onCancel}>Cancel</Button>
            <Button type="submit" disabled={pending || !name.trim() || !items.length}>{pending ? "Saving…" : "Save changes"}</Button>
          </div>
          {error && <p role="alert" className="w-full text-sm text-red-700">{error}</p>}
        </div>
        <label className="block max-w-lg text-sm font-medium">Template name
          <Input className="mt-1" required maxLength={150} value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        {departments.map((group) => {
          const tasks = items.filter((item) => item.group === group);
          const department = groups[group];
          return (
            <details key={group} open={group === firstDepartment} className="group rounded-control border border-line">
              <summary className="flex cursor-pointer list-none items-center gap-2 rounded-control bg-gray-100/70 px-3 py-2 text-sm font-semibold">
                <span>{department}</span>
                <Badge tone="neutral">{tasks.length} {tasks.length === 1 ? "task" : "tasks"}</Badge>
                <ChevronDown size={16} className="ml-auto text-muted transition-transform group-open:rotate-180" aria-hidden="true" />
              </summary>
              {tasks.length === 0 ? <p className="px-3 py-2 text-sm text-muted">No tasks in this department.</p> : (
                <div role="region" aria-label={`${department} tasks`} tabIndex={0} className="overflow-x-auto">
                  <table className="w-full min-w-[480px] text-left text-sm">
                    <thead className="border-b border-line text-xs text-muted"><tr>
                      <th scope="col" className="w-10 px-3 py-2">#</th>
                      <th scope="col" className="px-3 py-2">Task</th>
                      <th scope="col" className="w-20 px-3 py-2">Required</th>
                      <th scope="col" className="w-44 px-3 py-2 text-right">Actions</th>
                    </tr></thead>
                    <tbody className="divide-y divide-line">
                      {tasks.map((item, index) => (
                        <tr key={item.key}>
                          <td className="px-3 py-1.5 text-muted">{index + 1}</td>
                          <td className="min-w-32 break-words px-3 py-1.5">{item.title}</td>
                          <td className="px-3 py-1.5">
                            <input type="checkbox" role="switch" checked={item.required} disabled={pending} aria-label={`Required: ${item.title}`}
                              className="size-4 accent-emerald-700" onChange={(event) => update(item.key, { required: event.target.checked })} />
                          </td>
                          <td className="px-2 py-1.5">
                            <div className="flex justify-end gap-1 whitespace-nowrap">
                              <Button size="sm" variant="ghost" className="px-1.5" disabled={pending || index === 0}
                                aria-label={`Move ${item.title} up`} onClick={() => move(item.key, tasks[index - 1].key)}><ArrowUp size={14} /></Button>
                              <Button size="sm" variant="ghost" className="px-1.5" disabled={pending || index === tasks.length - 1}
                                aria-label={`Move ${item.title} down`} onClick={() => move(item.key, tasks[index + 1].key)}><ArrowDown size={14} /></Button>
                              <Button size="sm" variant="ghost" className="px-1.5" disabled={pending}
                                aria-label={`Edit ${item.title}`} onClick={() => setEditor({ key: item.key, item })}>Edit</Button>
                              <Button size="sm" variant="ghost" className="px-1.5 text-red-700" disabled={pending || items.length === 1}
                                aria-label={`Remove ${item.title}`} onClick={() => setItems((current) => current.filter((task) => task.key !== item.key))}>Remove</Button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <div className="px-2 py-1.5">
                <Button size="sm" variant="ghost" disabled={pending || items.length >= maxTasks} aria-label={`Add task to ${department}`}
                  onClick={() => setEditor({ item: { title: "", group, required: true } })}><Plus size={15} /> Add task</Button>
              </div>
            </details>
          );
        })}
      </form>
      {editor && <Modal title={editor.key === undefined ? "Add task" : "Edit task"} onClose={() => setEditor(undefined)}>
        <form className="space-y-3" onSubmit={saveTask}>
          <label className="block text-sm font-medium">Task name
            <Input name="title" defaultValue={editor.item.title} required maxLength={150}
              onInput={(event) => event.currentTarget.setCustomValidity("")} />
          </label>
          <div>
            <label htmlFor="exit-template-task-group" className="block text-sm font-medium">Department</label>
            <Select id="exit-template-task-group" name="group" defaultValue={editor.item.group}>
              {departments.map((group) => <option key={group} value={group}>{groups[group]}</option>)}
            </Select>
          </div>
          <label className="flex items-center gap-2 text-sm"><input name="required" type="checkbox" defaultChecked={editor.item.required} /> Required</label>
          <div className="flex gap-2">
            <Button type="submit">{editor.key === undefined ? "Add task" : "Apply task changes"}</Button>
            <Button variant="secondary" onClick={() => setEditor(undefined)}>Cancel</Button>
          </div>
        </form>
      </Modal>}
    </>
  );
}
