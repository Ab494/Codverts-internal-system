"use client";

import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { PageHeader } from "@/components/ui/page-header";
import { Pagination } from "@/components/ui/pagination";
import { apiClient } from "@/lib/api-client";
import { firstError } from "@/lib/errors";
import type { PaginatedResponse } from "@/lib/types";
import { useCan } from "@/lib/use-can";

import { TemplateDetail, type Template } from "./template-detail";
type Employee = { id: number; employee_id: string; name: string; department: number | null };
type Task = { id: number; title: string; completed_at: string | null };
type Checklist = { id: number; employee_name: string; template_name: string; tasks: Task[] };

const endpoint = "/people/onboarding/";

export default function OnboardingPage() {
  const { can, ready } = useCan();
  const allowed = can("people.manage_onboarding");
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<number | null>();
  const [assignments, setAssignments] = useState(false);
  const [assignTemplate, setAssignTemplate] = useState<number>();
  const [editor, setEditor] = useState<"template" | "checklist">();
  const [notice, setNotice] = useState("");

  const checklists = useQuery({
    queryKey: ["onboarding", "checklists", page, selected],
    queryFn: async ({ signal }) => (await apiClient.get<PaginatedResponse<Checklist>>(endpoint, {
      signal,
      params: { page, template: selected ?? undefined },
    })).data,
    enabled: allowed && assignments,
  });
  const templates = useQuery({
    queryKey: ["onboarding", "templates"],
    queryFn: async ({ signal }) => (await apiClient.get<Template[]>(endpoint + "templates/", { signal })).data,
    enabled: allowed,
  });
  const employees = useQuery({
    queryKey: ["onboarding", "employees"],
    queryFn: async ({ signal }) => (await apiClient.get<Employee[]>(endpoint + "employees/", { signal })).data,
    enabled: allowed && editor === "checklist",
  });
  const save = useMutation({
    mutationFn: async (form: FormData) => {
      if (editor === "template") {
        const { data } = await apiClient.post<Template>(endpoint + "templates/", {
          name: String(form.get("name")).trim(),
          tasks: String(form.get("tasks")).split("\n").map((line) => line.trim()).filter(Boolean),
        });
        return { message: "Template saved.", templateId: data.id };
      }
      await apiClient.post(endpoint, { employee: Number(form.get("employee")), template: Number(form.get("template")) });
      return { message: "Checklist assigned." };
    },
    onSuccess: async ({ message, templateId }) => {
      if (templateId) {
        setSelected(templateId);
        setAssignments(false);
      }
      setEditor(undefined);
      setPage(1);
      setNotice(message);
      await client.invalidateQueries({ queryKey: ["onboarding"] });
    },
  });
  const update = useMutation({
    mutationFn: async ({ checklist, task, completed }: { checklist: number; task: number; completed: boolean }) => {
      await apiClient.patch(`${endpoint}${checklist}/tasks/${task}/`, { completed });
    },
    onSuccess: () => client.invalidateQueries({ queryKey: ["onboarding"] }),
  });

  function openEditor(value: "template" | "checklist", templateId?: number) {
    setAssignTemplate(templateId);
    save.reset();
    setNotice("");
    setEditor(value);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    save.mutate(new FormData(event.currentTarget));
  }

  if (!ready) return <p role="status">Loading onboarding…</p>;
  if (!allowed) return <p>You don’t have access to onboarding.</p>;

  const data = checklists.data;
  const templateId = selected === undefined ? templates.data?.[0]?.id : selected;
  const department = templates.data?.find((template) => template.id === assignTemplate)?.department;
  const eligibleEmployees = employees.data?.filter((employee) => !department || department === employee.department);
  const optionsLoading = templates.isPending || employees.isPending;
  const optionsError = templates.isError || employees.isError;

  return (
    <div className="space-y-5">
      {notice && <p role="status" className="text-sm text-green-700">{notice}</p>}
      {!assignments && templateId ? (
        <TemplateDetail
          key={templateId}
          id={templateId}
          onBack={() => setSelected(null)}
          onAssign={(id) => openEditor("checklist", id)}
          onAssignments={() => { setSelected(templateId); setPage(1); setAssignments(true); }}
          onDuplicate={setSelected}
        />
      ) : (
        <PageHeader
          title={assignments ? "Onboarding assignments" : "Onboarding templates"}
          actions={assignments ? (
            <Button variant="secondary" onClick={() => setAssignments(false)}>Back to templates</Button>
          ) : (
            <>
              <Button variant="secondary" onClick={() => { setPage(1); setAssignments(true); }}>View assignments</Button>
              <Button onClick={() => openEditor("template")}>New template</Button>
            </>
          )}
        />
      )}
      {!assignments && !templateId && (
        <Card>
          {templates.isPending && <p role="status">Loading templates…</p>}
          {templates.isError && <p role="alert">Couldn’t load templates. <Button onClick={() => void templates.refetch()}>Retry</Button></p>}
          {templates.data?.length === 0 && <p>Create a template to start onboarding new hires.</p>}
          <ul className="divide-y divide-line">
            {templates.data?.map((template) => (
              <li key={template.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div><p className="font-semibold">{template.name}</p><p className="text-sm text-muted">{template.items.length} tasks · {template.category}</p></div>
                <Button variant="secondary" onClick={() => setSelected(template.id)}>View template</Button>
              </li>
            ))}
          </ul>
        </Card>
      )}
      {assignments && (
        <>
      {update.isError && <p role="alert" className="text-sm text-red-700">{firstError(update.error)}</p>}
      {checklists.isPending && <p role="status">Loading checklists…</p>}
      {checklists.isError && <p role="alert">Couldn’t load checklists. <Button onClick={() => void checklists.refetch()}>Retry</Button></p>}
      {data?.results.length === 0 && <Card className="p-5">There are no onboarding assignments to show.</Card>}
      {data?.results.map((checklist) => {
        const completed = checklist.tasks.filter((task) => task.completed_at).length;
        return (
          <Card key={checklist.id} className="p-5">
            <h2 className="font-semibold">{checklist.employee_name}</h2>
            <p className="text-sm text-muted">{checklist.template_name} · {completed} of {checklist.tasks.length} complete</p>
            <ul className="mt-3 divide-y divide-line">
              {checklist.tasks.map((task) => (
                <li key={task.id}>
                  <label className="flex min-h-11 items-center gap-3 text-sm">
                    <input
                      type="checkbox"
                      checked={Boolean(task.completed_at)}
                      disabled={update.isPending}
                      onChange={(event) => update.mutate({
                        checklist: checklist.id, task: task.id, completed: event.target.checked,
                      })}
                    />
                    {task.title}
                  </label>
                </li>
              ))}
            </ul>
          </Card>
        );
      })}
      {data && (data.next || data.previous) && (
        <Pagination page={page} count={data.count} hasNext={Boolean(data.next)}
          hasPrevious={Boolean(data.previous)} noun="checklists" onPageChange={setPage} />
      )}
        </>
      )}
      {editor && (
        <Modal title={editor === "template" ? "New onboarding template" : "Assign checklist"}
          onClose={() => { if (!save.isPending) setEditor(undefined); }}>
          <form onSubmit={submit} className="space-y-4">
            {editor === "template" ? (
              <>
                <label className="block space-y-1 text-sm">
                  <span>Template name</span>
                  <Input name="name" required maxLength={150} />
                </label>
                <label className="block space-y-1 text-sm">
                  <span>Tasks (one per line)</span>
                  <Textarea name="tasks" required rows={5} placeholder="Set up work email" />
                </label>
              </>
            ) : (
              <>
                {optionsError && <p role="alert">Couldn’t load employees or templates. Close this form and try again.</p>}
                {!optionsError && optionsLoading && <p role="status">Loading employees and templates…</p>}
                {templates.data?.length === 0 && <p className="text-sm">Create a template before assigning a checklist.</p>}
                {eligibleEmployees?.length === 0 && <p className="text-sm">No employees are available for this template.</p>}
                <div className="space-y-1 text-sm">
                  <label htmlFor="onboarding-employee" className="block">Employee</label>
                  <Select id="onboarding-employee" name="employee" defaultValue="" required>
                    <option value="" disabled>Choose an employee</option>
                    {eligibleEmployees?.map((employee) => <option key={employee.id} value={employee.id}>{employee.name} ({employee.employee_id})</option>)}
                  </Select>
                </div>
                <div className="space-y-1 text-sm">
                  <label htmlFor="onboarding-template" className="block">Template</label>
                  <Select id="onboarding-template" name="template" defaultValue={assignTemplate ?? ""} required>
                    <option value="" disabled>Choose a template</option>
                    {templates.data?.filter((template) => !assignTemplate || template.id === assignTemplate).map((template) => <option key={template.id} value={template.id}>{template.name}</option>)}
                  </Select>
                </div>
              </>
            )}
            {save.isError && <p role="alert" className="text-sm text-red-700">{firstError(save.error)}</p>}
            <Button type="submit" disabled={save.isPending || (editor === "checklist" && (!templates.data?.length || !eligibleEmployees?.length))}>
              {save.isPending ? "Saving…" : editor === "template" ? "Save template" : "Assign checklist"}
            </Button>
          </form>
        </Modal>
      )}
    </div>
  );
}
