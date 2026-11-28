"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";

import { Button, buttonClass } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiClient } from "@/lib/api-client";
import { firstError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { useCan } from "@/lib/use-can";
import { endpoint, groups, type Template, type TemplateItem } from "../../types";

import { TaskSection } from "./task-section";
import { TemplateEditor } from "./template-editor";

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
            {Object.entries(groups).map(([group, department]) => {
              const items = data.items.filter((item) => item.group === group);
              return (
                <TaskSection key={group} department={department} count={items.length} open={group === data.items[0]?.group}>
                  {items.length > 0 && <div className="overflow-x-auto" role="region" aria-label={`${department} tasks`} tabIndex={0}>
                    <table className="w-full text-left text-sm">
                      <thead className="border-b border-line text-xs text-muted"><tr>
                        <th scope="col" className="w-10 px-3 py-2">#</th>
                        <th scope="col" className="px-3 py-2">Task</th>
                        <th scope="col" className="w-24 px-3 py-2">Required</th>
                      </tr></thead>
                      <tbody className="divide-y divide-line">
                        {items.map((item, index) => <tr key={index}>
                          <td className="px-3 py-1.5 text-muted">{index + 1}</td>
                          <td className="break-words px-3 py-1.5">{item.title}</td>
                          <td className="px-3 py-1.5 text-xs text-muted">{item.required ? "Required" : "Optional"}</td>
                        </tr>)}
                      </tbody>
                    </table>
                  </div>}
                </TaskSection>
              );
            })}
          </Card>
        )}
      </>}
    </div>
  );
}
