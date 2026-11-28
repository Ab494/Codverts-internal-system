"use client";

import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { PageHeader } from "@/components/ui/page-header";
import { Pagination } from "@/components/ui/pagination";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiClient } from "@/lib/api-client";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import type { PaginatedResponse } from "@/lib/types";
import { useCan } from "@/lib/use-can";

const endpoint = "/people/offboarding/";
type Template = { id: number; name: string };
type Employee = { id: number; employee_id: string; name: string };
type Task = { id: number; title: string; required: boolean; completed_at: string | null };
type ExitCase = {
  id: number;
  employee_name: string;
  last_working_day: string;
  reason: string;
  status: "open" | "completed" | "cancelled";
  template_name: string;
  tasks: Task[];
};
type Panel = "template" | "exit" | "checklist";

export default function OffboardingPage() {
  const { can, ready } = useCan();
  const allowed = can("people.manage_offboarding");
  const client = useQueryClient();
  const [panel, setPanel] = useState<Panel>();
  const [selected, setSelected] = useState<number>();
  const [page, setPage] = useState(1);
  const [notice, setNotice] = useState("");

  const exits = useQuery({
    queryKey: ["offboarding", "exits", page],
    queryFn: async ({ signal }) => (await apiClient.get<PaginatedResponse<ExitCase>>(endpoint, { signal, params: { page } })).data,
    enabled: allowed,
  });
  const templates = useQuery({
    queryKey: ["offboarding", "templates"],
    queryFn: async ({ signal }) => (await apiClient.get<Template[]>(endpoint + "templates/", { signal })).data,
    enabled: allowed && panel === "exit",
  });
  const employees = useQuery({
    queryKey: ["offboarding", "employees"],
    queryFn: async ({ signal }) => (await apiClient.get<Employee[]>(endpoint + "employees/", { signal })).data,
    enabled: allowed && panel === "exit",
  });
  const save = useMutation({
    mutationFn: async (form: FormData) => {
      if (panel === "template") {
        await apiClient.post(endpoint + "templates/", {
          name: String(form.get("name")).trim(),
          tasks: String(form.get("tasks")).split("\n").map((line) => line.trim()).filter(Boolean),
        });
        return "Template saved.";
      }
      await apiClient.post(endpoint, {
        employee: Number(form.get("employee")), template: Number(form.get("template")),
        last_working_day: form.get("last_working_day"), reason: String(form.get("reason")).trim(),
      });
      return "Exit case opened.";
    },
    onSuccess: async (message) => {
      setPanel(undefined);
      setPage(1);
      setNotice(message);
      await client.invalidateQueries({ queryKey: ["offboarding"] });
    },
  });
  const update = useMutation({
    mutationFn: async ({ id, task, completed }: { id: number; task: number; completed: boolean }) => {
      await apiClient.patch(`${endpoint}${id}/tasks/${task}/`, { completed });
    },
    onSuccess: () => client.invalidateQueries({ queryKey: ["offboarding", "exits"] }),
  });
  const closeCase = useMutation({
    mutationFn: async ({ id, status }: { id: number; status: "completed" | "cancelled" }) => {
      await apiClient.patch(`${endpoint}${id}/transition/`, { status });
    },
    onSuccess: () => client.invalidateQueries({ queryKey: ["offboarding"] }),
  });

  function openPanel(value: Panel, id?: number) {
    save.reset();
    update.reset();
    closeCase.reset();
    setNotice("");
    setSelected(id);
    setPanel(value);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    save.mutate(new FormData(event.currentTarget));
  }

  if (!ready) return <p role="status">Loading offboarding…</p>;
  if (!allowed) return <p>You don’t have access to offboarding.</p>;
  const data = exits.data;
  const current = data?.results.find((item) => item.id === selected);
  const pending = save.isPending || update.isPending || closeCase.isPending;
  const optionsFailed = templates.isError || employees.isError;
  const optionsLoading = templates.isPending || employees.isPending;
  const error = save.error ?? update.error ?? closeCase.error;

  return (
    <div className="min-w-0 space-y-5">
      <PageHeader title="Offboarding" description="Track exit cases, last working days, and handover tasks."
        actions={<div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => openPanel("template")}>New template</Button>
          <Button onClick={() => openPanel("exit")}>Open exit case</Button>
        </div>} />
      {notice && <p role="status" className="text-sm text-green-700">{notice}</p>}
      <Card className="min-w-0">
        {exits.isPending && <p role="status">Loading exit cases…</p>}
        {exits.isError && <p role="alert">Couldn’t load exit cases. <Button onClick={() => void exits.refetch()}>Retry</Button></p>}
        {data && (
          <div className="relative overflow-x-auto rounded-card border border-line" role="region" aria-label="Exit cases" tabIndex={0}>
            <table className="w-full min-w-[640px] text-left text-sm">
              <thead className="bg-gray-100 text-xs">
                <tr>{["Employee", "Last working day", "Checklist", "Progress", "Status", "Action"].map((heading) => <th key={heading} scope="col" className="p-3">{heading}</th>)}</tr>
              </thead>
              <tbody className="divide-y divide-line">
                {!data.results.length && <tr><td colSpan={6} className="p-5 text-center text-muted">No exit cases yet. Create a template, then open an exit case.</td></tr>}
                {data.results.map((item) => (
                  <tr key={item.id}>
                    <td className="p-3 font-semibold">{item.employee_name}</td>
                    <td className="p-3">{formatDate(item.last_working_day)}</td>
                    <td className="p-3">{item.template_name || "–"}</td>
                    <td className="p-3">{item.tasks.filter((task) => task.completed_at).length} of {item.tasks.length} complete</td>
                    <td className="p-3"><StatusBadge status={item.status === "open" ? "in_progress" : item.status} /></td>
                    <td className="p-3"><Button size="sm" variant="secondary" onClick={() => openPanel("checklist", item.id)}>View case</Button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && (data.next || data.previous) && <Pagination page={page} count={data.count} hasNext={!!data.next} hasPrevious={!!data.previous} noun="exit cases" onPageChange={setPage} />}
      </Card>
      {panel && (
        <Modal title={panel === "template" ? "New offboarding template" : panel === "exit" ? "Open exit case" : `Offboarding for ${current?.employee_name ?? "employee"}`}
          onClose={() => { if (!pending) setPanel(undefined); }}>
          {panel === "checklist" && current ? (
            <div className="space-y-3">
              <p className="text-sm text-muted">Last working day {formatDate(current.last_working_day)}</p>
              {current.reason && <p className="whitespace-pre-wrap break-words text-sm">{current.reason}</p>}
              <ul className="divide-y divide-line">
                {current.tasks.map((task) => (
                  <li key={task.id}><label className="flex min-h-11 items-center gap-3 text-sm">
                    <input type="checkbox" checked={!!task.completed_at} disabled={pending || current.status !== "open"}
                      onChange={(event) => update.mutate({ id: current.id, task: task.id, completed: event.target.checked })} />
                    {task.title}{!task.required && <span className="text-xs text-muted">Optional</span>}
                  </label></li>
                ))}
              </ul>
              {current.status === "open" && (
                <div className="flex flex-wrap gap-2">
                  <Button disabled={pending || current.tasks.some((task) => task.required && !task.completed_at)}
                    onClick={() => closeCase.mutate({ id: current.id, status: "completed" })}>Complete exit case</Button>
                  <Button variant="secondary" disabled={pending} onClick={() => {
                    if (window.confirm("Cancel this exit case?")) closeCase.mutate({ id: current.id, status: "cancelled" });
                  }}>Cancel exit case</Button>
                </div>
              )}
              {error && <p role="alert" className="text-sm text-red-700">{firstError(error)}</p>}
            </div>
          ) : panel !== "checklist" && (
            <form className="space-y-4" onSubmit={submit}>
              {panel === "template" ? (
                <>
                  <label className="block text-sm">Template name<Input name="name" required maxLength={150} /></label>
                  <label className="block text-sm">Tasks (one per line)<Textarea name="tasks" required rows={5} placeholder={"Hand over active work\nReturn equipment\nRemove system access"} /></label>
                </>
              ) : (
                <>
                  {optionsFailed && <p role="alert">Couldn’t load employees or templates. Close the form and try again.</p>}
                  {!optionsFailed && optionsLoading && <p role="status">Loading employees and templates…</p>}
                  {templates.data?.length === 0 && <p className="text-sm">Create a template before opening an exit case.</p>}
                  {employees.data?.length === 0 && <p className="text-sm">No employees are available for a new exit case.</p>}
                  <div><label className="block text-sm" htmlFor="exit-employee">Employee</label><Select id="exit-employee" name="employee" required defaultValue="">
                    <option value="" disabled>Choose an employee</option>
                    {employees.data?.map((item) => <option key={item.id} value={item.id}>{item.name} ({item.employee_id})</option>)}
                  </Select></div>
                  <div><label className="block text-sm" htmlFor="exit-template">Checklist template</label><Select id="exit-template" name="template" required defaultValue="">
                    <option value="" disabled>Choose a template</option>
                    {templates.data?.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                  </Select></div>
                  <label className="block text-sm">Last working day<Input name="last_working_day" type="date" required /></label>
                  <label className="block text-sm">Reason (optional)<Textarea name="reason" maxLength={1000} /></label>
                </>
              )}
              {error && <p role="alert" className="text-sm text-red-700">{firstError(error)}</p>}
              <Button type="submit" disabled={pending || (panel === "exit" && (!employees.data?.length || !templates.data?.length))}>
                {pending ? "Saving…" : panel === "template" ? "Save template" : "Open exit case"}
              </Button>
            </form>
          )}
        </Modal>
      )}
    </div>
  );
}
