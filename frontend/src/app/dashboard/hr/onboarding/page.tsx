"use client";

import { useState, type FormEvent } from "react";
import { CircleCheck, ClipboardPlus, Layers, MoreHorizontal, TriangleAlert, Users } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge } from "@/components/ui/status-badge";
import { Pagination } from "@/components/ui/pagination";
import { apiClient } from "@/lib/api-client";
import { firstError } from "@/lib/errors";
import { formatDate, initials } from "@/lib/format";
import type { PaginatedResponse } from "@/lib/types";
import { useCan } from "@/lib/use-can";

import { TemplateDetail, type Template } from "./template-detail";
type Employee = { id: number; employee_id: string; name: string; department: number | null };
type Task = { id: number; title: string; required: boolean; completed_at: string | null };
type Checklist = {
  id: number;
  employee_name: string;
  job_title: string;
  department_name: string;
  template_name: string;
  created_at: string;
  due_date: string | null;
  tasks: Task[];
};
type Summary = { active: number; completed: number; overdue: number; templates: number; total: number; today: string };
type Tab = "Onboardings" | "Templates" | "Reports";
const tabs: Tab[] = ["Onboardings", "Templates", "Reports"];
const metrics = [
  { key: "active", label: "Active Onboardings", icon: Users, color: "bg-teal-100 text-teal-800" },
  { key: "completed", label: "Completed", icon: CircleCheck, color: "bg-green-100 text-green-800" },
  { key: "overdue", label: "Overdue", icon: TriangleAlert, color: "bg-red-100 text-red-800" },
  { key: "templates", label: "Templates", icon: Layers, color: "bg-violet-100 text-violet-800" },
] as const;

const endpoint = "/people/onboarding/";

export default function OnboardingPage() {
  const { can, ready } = useCan();
  const allowed = can("people.manage_onboarding");
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<number>();
  const [tab, setTab] = useState<Tab>("Onboardings");
  const [filterTemplate, setFilterTemplate] = useState<number>();
  const [activeChecklist, setActiveChecklist] = useState<number>();
  const [assignTemplate, setAssignTemplate] = useState<number>();
  const [editor, setEditor] = useState<"template" | "checklist">();
  const [notice, setNotice] = useState("");

  const checklists = useQuery({
    queryKey: ["onboarding", "checklists", page, filterTemplate],
    queryFn: async ({ signal }) => (await apiClient.get<PaginatedResponse<Checklist>>(endpoint, {
      signal,
      params: { page, template: filterTemplate },
    })).data,
    enabled: allowed && tab === "Onboardings",
  });
  const summary = useQuery({
    queryKey: ["onboarding", "summary"],
    queryFn: async ({ signal }) => (await apiClient.get<Summary>(endpoint + "summary/", { signal })).data,
    enabled: allowed,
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
      await apiClient.post(endpoint, { employee: Number(form.get("employee")), template: Number(form.get("template")), due_date: form.get("due_date") || null });
      return { message: "Checklist assigned." };
    },
    onSuccess: async ({ message, templateId }) => {
      if (templateId) {
        setSelected(templateId);
        setTab("Templates");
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
  const currentChecklist = data?.results.find((checklist) => checklist.id === activeChecklist);
  const stats = summary.data;

  function changeTab(value: Tab) {
    setTab(value);
    setSelected(undefined);
    setFilterTemplate(undefined);
    setPage(1);
  }
  const department = templates.data?.find((template) => template.id === assignTemplate)?.department;
  const eligibleEmployees = employees.data?.filter((employee) => !department || department === employee.department);
  const optionsLoading = templates.isPending || employees.isPending;
  const optionsError = templates.isError || employees.isError;

  return (
    <div className="min-w-0 space-y-5">
      {notice && <p role="status" className="text-sm text-green-700">{notice}</p>}
      {tab === "Templates" && selected ? (
        <TemplateDetail
          key={selected}
          id={selected}
          onBack={() => setSelected(undefined)}
          onAssign={(id) => openEditor("checklist", id)}
          onAssignments={() => {
            changeTab("Onboardings");
            setFilterTemplate(selected);
          }}
          onDuplicate={setSelected}
        />
      ) : (
        <>
          <PageHeader
            title="Onboarding"
            description="Manage employee onboarding, templates and progress."
            actions={
              <div className="flex flex-wrap gap-2">
                <Button variant="secondary" onClick={() => openEditor("template")}><ClipboardPlus size={16} /> New template</Button>
                <Button onClick={() => openEditor("checklist")}><Users size={17} /> Assign onboarding</Button>
              </div>
            }
          />
          <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
            {metrics.map(({ key, label, icon: Icon, color }) => (
              <Card key={key} className="flex min-w-0 flex-wrap items-center gap-2 p-3 sm:flex-nowrap">
                <span className={`rounded-xl p-2.5 ${color}`}><Icon size={22} /></span>
                <div><p className="text-sm font-medium">{label}</p><p className="text-xl font-bold">{stats?.[key] ?? "–"}</p></div>
              </Card>
            ))}
          </div>
          {summary.isError && <p role="alert" className="text-sm">Couldn’t load onboarding totals. <Button size="sm" onClick={() => void summary.refetch()}>Retry</Button></p>}
          <nav aria-label="Onboarding views" className="flex flex-wrap gap-1 border-b border-line pb-2">
            {tabs.map((item) => (
              <Button key={item} aria-current={tab === item ? "page" : undefined}
                variant={tab === item ? "primary" : "secondary"} onClick={() => changeTab(item)}>{item}</Button>
            ))}
          </nav>
          {tab === "Templates" && (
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
          {tab === "Reports" && (
            <Card>
              <h2 className="font-semibold">Onboarding completion</h2>
              {stats && <p className="mt-2 text-sm">{stats.completed} of {stats.total} assignments complete ({stats.total ? Math.round(100 * stats.completed / stats.total) : 0}%). {stats.overdue} overdue.</p>}
              {summary.isPending && <p role="status">Loading report…</p>}
            </Card>
          )}
          {tab === "Onboardings" && (
            <Card className="min-h-[24rem] min-w-0 p-4">
              {filterTemplate && <Button size="sm" variant="secondary" onClick={() => { setFilterTemplate(undefined); setPage(1); }}>Show all templates</Button>}
              {checklists.isPending && <p role="status">Loading onboardings…</p>}
              {checklists.isError && <p role="alert">Couldn’t load onboardings. <Button onClick={() => void checklists.refetch()}>Retry</Button></p>}
              {data && (
                <div className="relative w-full min-w-0 overflow-x-auto rounded-card border border-line" tabIndex={0} role="region" aria-label="Onboarding assignments">
                  <table className="w-full min-w-[850px] text-left text-sm">
                    <thead className="bg-gray-100/80 text-xs text-ink">
                      <tr>{["Employee", "Role / Department", "Template", "Progress", "Assigned on", "Due date", "Status", "Actions"].map((heading) => (
                        <th key={heading} scope="col" aria-label={heading === "Actions" ? heading : undefined} className="px-3 py-3">{heading === "Actions" ? null : heading}</th>
                      ))}</tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {data.results.length === 0 && <tr><td colSpan={8} className="p-5 text-center text-muted">No onboarding assignments to show.</td></tr>}
                      {data.results.map((checklist) => {
                        const finished = checklist.tasks.filter((task) => task.completed_at).length;
                        const total = checklist.tasks.length;
                        const percent = total ? Math.round(100 * finished / total) : 0;
                        const complete = total > 0 && checklist.tasks.every((task) => !task.required || task.completed_at);
                        const overdue = Boolean(checklist.due_date && stats && checklist.due_date < stats.today);
                        return (
                          <tr key={checklist.id} className="align-middle">
                            <td className="px-3 py-2.5">
                              <div className="flex items-center gap-2 font-semibold">
                                <span className="rounded-full bg-sky-100 p-2 text-xs text-sky-900">{initials(checklist.employee_name)}</span>
                                {checklist.employee_name}
                              </div>
                            </td>
                            <td className="px-3 py-2.5"><p>{checklist.job_title || "–"}</p><p className="text-xs text-muted">{checklist.department_name || "Unassigned"}</p></td>
                            <td className="px-3 py-2.5">{checklist.template_name}</td>
                            <td className="px-3 py-2.5">
                              <div className="flex items-center gap-2">
                                <progress aria-label={`Progress for ${checklist.employee_name}`} value={finished} max={total || 1} className="h-2 w-20 overflow-hidden rounded-full accent-emerald-600" />
                                <div className="text-xs font-medium">{finished}/{total}<p className="text-muted">({percent}%)</p></div>
                              </div>
                            </td>
                            <td className="whitespace-nowrap px-3 py-2.5">{formatDate(checklist.created_at)}</td>
                            <td className="whitespace-nowrap px-3 py-2.5">{formatDate(checklist.due_date)}</td>
                            <td className="px-3 py-2.5"><StatusBadge status={complete ? "completed" : overdue ? "overdue" : "in_progress"} className="whitespace-nowrap rounded-full" /></td>
                            <td className="px-3 py-2.5">
                              <Button size="sm" variant="secondary" aria-label={`View checklist for ${checklist.employee_name}`} onClick={() => {
                                update.reset();
                                setActiveChecklist(checklist.id);
                              }}><MoreHorizontal size={16} /></Button>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
              {data && (data.next || data.previous) && (
                <Pagination page={page} count={data.count} hasNext={Boolean(data.next)}
                  hasPrevious={Boolean(data.previous)} noun="assignments" onPageChange={setPage} />
              )}
            </Card>
          )}
        </>
      )}
      {currentChecklist && (
        <Modal title={`Onboarding for ${currentChecklist.employee_name}`} onClose={() => setActiveChecklist(undefined)}>
          <p className="mb-2 text-sm text-muted">{currentChecklist.template_name}</p>
          {update.isError && <p role="alert" className="text-sm text-red-700">{firstError(update.error)}</p>}
          <ul className="divide-y divide-line">
            {currentChecklist.tasks.map((task) => (
              <li key={task.id}>
                <label className="flex min-h-11 items-center gap-3 text-sm">
                  <input type="checkbox" checked={Boolean(task.completed_at)} disabled={update.isPending}
                    onChange={(event) => update.mutate({
                      checklist: currentChecklist.id, task: task.id, completed: event.target.checked,
                    })} />
                  {task.title}{!task.required && <span className="text-xs text-muted">Optional</span>}
                </label>
              </li>
            ))}
          </ul>
        </Modal>
      )}
      {editor && (
        <Modal title={editor === "template" ? "New onboarding template" : "Assign onboarding"}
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
                {assignTemplate && eligibleEmployees?.length === 0 && <p className="text-sm">No employees are available for this template.</p>}
                <div className="space-y-1 text-sm">
                  <label htmlFor="onboarding-template" className="block">Template</label>
                  <Select id="onboarding-template" name="template" value={assignTemplate ?? ""}
                    onChange={(event) => setAssignTemplate(Number(event.target.value) || undefined)} required>
                    <option value="" disabled>Choose a template</option>
                    {templates.data?.map((template) => <option key={template.id} value={template.id}>{template.name}</option>)}
                  </Select>
                </div>
                <div className="space-y-1 text-sm">
                  <label htmlFor="onboarding-employee" className="block">Employee</label>
                  <Select key={assignTemplate ?? "none"} id="onboarding-employee" name="employee" defaultValue="" required disabled={!assignTemplate}>
                    <option value="" disabled>Choose an employee</option>
                    {eligibleEmployees?.map((employee) => <option key={employee.id} value={employee.id}>{employee.name} ({employee.employee_id})</option>)}
                  </Select>
                </div>
                <div className="space-y-1 text-sm">
                  <label htmlFor="onboarding-due-date" className="block">Due date (optional)</label>
                  <Input id="onboarding-due-date" name="due_date" type="date" />
                </div>
              </>
            )}
            {save.isError && <p role="alert" className="text-sm text-red-700">{firstError(save.error)}</p>}
            <Button type="submit" disabled={save.isPending || (editor === "checklist" && (!assignTemplate || !eligibleEmployees?.length))}>
              {save.isPending ? "Saving…" : editor === "template" ? "Save template" : "Assign onboarding"}
            </Button>
          </form>
        </Modal>
      )}
    </div>
  );
}
