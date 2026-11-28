"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";

import { Button, buttonClass } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/field";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiClient } from "@/lib/api-client";
import { firstError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { useCan } from "@/lib/use-can";
import { endpoint, groups, type Group, type Template, type TemplateItem } from "../../types";

const registerPath = "/dashboard/hr/offboarding?tab=templates";

export default function OffboardingTemplatePage() {
  return <Suspense fallback={<p role="status">Loading template…</p>}><TemplatePage /></Suspense>;
}

function TemplatePage() {
  const { id } = useParams<{ id: string }>();
  const params = useSearchParams();
  const router = useRouter();
  const viewPath = `/dashboard/hr/offboarding/templates/${id}`;
  const { ready, can } = useCan();
  const allowed = can("people.manage_offboarding");
  const editing = params.get("edit") === "1";
  const [notice, setNotice] = useState("");
  const client = useQueryClient();
  const key = ["offboarding", "template", id];
  const template = useQuery({
    queryKey: key,
    queryFn: async ({ signal }) => (await apiClient.get<Template>(`${endpoint}templates/${id}/`, { signal })).data,
    enabled: allowed,
  });
  const save = useMutation({
    mutationFn: async (values: { name: string; items: TemplateItem[] }) =>
      (await apiClient.patch<Template>(`${endpoint}templates/${id}/`, values)).data,
    onSuccess: async (data) => {
      client.setQueryData(key, data);
      router.replace(viewPath);
      setNotice("Template saved.");
      await client.invalidateQueries({ queryKey: ["offboarding"] });
    },
  });

  if (!ready || (allowed && template.isPending)) return <p role="status">Loading template…</p>;
  if (!allowed) return <p>You don’t have access to offboarding.</p>;
  const data = template.data;
  const showEditor = !!data?.is_active && editing;
  return (
    <div className="min-w-0 space-y-4">
      <Link href={registerPath} className={buttonClass("ghost", "sm")}><ArrowLeft size={16} /> Back to templates</Link>
      {!data ? <p role="alert">Couldn’t load this template. <Button onClick={() => void template.refetch()}>Retry</Button></p> : <>
        <PageHeader title={data.name} description={`${data.task_count} tasks · ${data.assigned} assigned`}
          actions={<div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={data.is_active ? "active" : "archived"} className={data.is_active ? "rounded-full bg-green-800 text-white" : "rounded-full"} />
            {data.is_active && !showEditor && <>
              <Button variant="secondary" onClick={() => { save.reset(); setNotice(""); router.push(viewPath + "?edit=1"); }}>Edit</Button>
              <Link className={buttonClass()} href={`${registerPath}&assign=${data.id}`}>Assign template</Link>
            </>}
          </div>} />
        {notice && <p role="status" className="text-sm text-green-800">{notice}</p>}
        {showEditor ? (
          <Card>
            <TemplateEditor template={data} pending={save.isPending} error={save.isError ? firstError(save.error) : undefined}
              onCancel={() => { save.reset(); router.replace(viewPath); }} onSave={(values) => save.mutate(values)} />
          </Card>
        ) : (
          <Card className="space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h2 className="font-semibold">Checklist tasks</h2>
              {data.updated_at && <p className="text-sm text-muted">Last updated {formatDateTime(data.updated_at)}</p>}
            </div>
            {Object.entries(groups).map(([key, label]) => {
              const items = data.items.filter((item) => item.group === key);
              return <section key={key} className="rounded-control border border-line">
                <h3 className="flex justify-between gap-2 bg-gray-100/70 px-3 py-2 text-sm font-semibold"><span>{label}</span><span>{items.length}</span></h3>
                {items.length === 0 ? <p className="px-3 py-2 text-sm text-muted">No tasks</p> : (
                  <ul className="divide-y divide-line">
                    {items.map((item, index) => <li key={index} className="flex justify-between gap-3 px-3 py-2 text-sm">
                      <span className="min-w-0 break-words">{item.title}</span>
                      <span className="shrink-0 text-xs text-muted">{item.required ? "Required" : "Optional"}</span>
                    </li>)}
                  </ul>
                )}
              </section>;
            })}
          </Card>
        )}
      </>}
    </div>
  );
}

function TemplateEditor({ template, pending, error, onSave, onCancel }: {
  template: Template;
  pending: boolean;
  error?: string;
  onSave: (values: { name: string; items: TemplateItem[] }) => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState(template.name);
  const [items, setItems] = useState(() => template.items.map((item, index) => ({ ...item, key: index })));
  const [nextKey, setNextKey] = useState(template.items.length);
  function update(key: number, values: Partial<TemplateItem>) {
    setItems((current) => current.map((item) => item.key === key ? { ...item, ...values } : item));
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSave({ name: name.trim(), items: items.map(({ title, group, required }) => ({ title: title.trim(), group, required })) });
  }
  return (
    <form className="space-y-4" onSubmit={submit}>
      <label className="block text-sm font-medium">Template name<Input required maxLength={150} value={name} onChange={(event) => setName(event.target.value)} /></label>
      <p className="text-sm text-muted">Changes apply to new assignments. Existing exit checklists keep their tasks.</p>
      <ol className="divide-y divide-line">
        {items.map((item, index) => <li key={item.key} className="grid items-end gap-2 py-2 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_auto_auto]">
          <label className="block min-w-0 text-xs font-medium">Task {index + 1}<Input required maxLength={150} value={item.title} onChange={(event) => update(item.key, { title: event.target.value })} /></label>
          <div>
            <label htmlFor={`offboarding-group-${item.key}`} className="block text-xs font-medium">Department</label>
            <Select id={`offboarding-group-${item.key}`} value={item.group} onChange={(event) => update(item.key, { group: event.target.value as Group })}>
              {Object.entries(groups).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </Select>
          </div>
          <label className="flex items-center gap-1 py-2 text-xs"><input type="checkbox" checked={item.required} onChange={(event) => update(item.key, { required: event.target.checked })} /> Required</label>
          <Button variant="ghost" size="sm" disabled={pending || items.length === 1} aria-label={`Remove task ${index + 1}`} onClick={() => setItems(items.filter((task) => task.key !== item.key))}>Remove</Button>
        </li>)}
      </ol>
      <Button variant="secondary" size="sm" disabled={pending || items.length >= 50} onClick={() => {
        setItems([...items, { key: nextKey, title: "", group: "hr", required: true }]);
        setNextKey(nextKey + 1);
      }}>Add task</Button>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      <div className="flex gap-2">
        <Button type="submit" disabled={pending || !name.trim() || !items.length || items.some((item) => !item.title.trim())}>{pending ? "Saving…" : "Save template"}</Button>
        <Button variant="secondary" disabled={pending} onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  );
}
