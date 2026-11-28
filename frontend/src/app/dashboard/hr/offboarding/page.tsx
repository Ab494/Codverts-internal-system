"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Button, buttonClass } from "@/components/ui/button";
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

import { endpoint, groups, type Employee, type ExitCase, type Template } from "./types";

const tabs = ["Exit Cases", "Templates", "Reports"] as const;
type Tab = typeof tabs[number];
type Report = { open: number; completed: number; cancelled: number; groups: { group: keyof typeof groups; tasks: number; completed: number }[] };

export default function OffboardingPage() {
  const { can, ready } = useCan();
  const allowed = can("people.manage_offboarding");
  const client = useQueryClient();
  const [panel, setPanel] = useState<"template" | "exit">();
  const [tab, setTab] = useState<Tab>("Exit Cases");
  const [page, setPage] = useState(1);
  const [notice, setNotice] = useState("");

  const exits = useQuery({
    queryKey: ["offboarding", "exits", page],
    queryFn: async ({ signal }) => (await apiClient.get<PaginatedResponse<ExitCase>>(endpoint, { signal, params: { page } })).data,
    enabled: allowed && tab === "Exit Cases",
  });
  const templates = useQuery({
    queryKey: ["offboarding", "templates"],
    queryFn: async ({ signal }) => (await apiClient.get<Template[]>(endpoint + "templates/", { signal })).data,
    enabled: allowed && (panel === "exit" || tab === "Templates"),
  });
  const employees = useQuery({
    queryKey: ["offboarding", "employees"],
    queryFn: async ({ signal }) => (await apiClient.get<Employee[]>(endpoint + "employees/", { signal })).data,
    enabled: allowed && panel === "exit",
  });
  const report = useQuery({
    queryKey: ["offboarding", "report"],
    queryFn: async ({ signal }) => (await apiClient.get<Report>(endpoint + "report/", { signal })).data,
    enabled: allowed && tab === "Reports",
  });
  const save = useMutation({
    mutationFn: async (form: FormData) => {
      if (panel === "template") {
        await apiClient.post(endpoint + "templates/", {
          name: String(form.get("name")).trim(),
          items: Object.keys(groups).flatMap((group) => String(form.get(group) ?? "").split("\n")
            .map((title) => title.trim()).filter(Boolean).map((title) => ({ title, group, required: true }))),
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
  function openPanel(value: "template" | "exit") {
    save.reset();
    setNotice("");
    setPanel(value);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    save.mutate(new FormData(event.currentTarget));
  }

  if (!ready) return <p role="status">Loading offboarding…</p>;
  if (!allowed) return <p>You don’t have access to offboarding.</p>;
  const data = exits.data;
  const pending = save.isPending;
  const optionsFailed = templates.isError || employees.isError;
  const optionsLoading = templates.isPending || employees.isPending;
  const error = save.error;

  return (
    <div className="min-w-0 space-y-5">
      <PageHeader title="Offboarding" description="Track exit cases, last working days, and handover tasks."
        actions={<div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => openPanel("template")}>New template</Button>
          <Button onClick={() => openPanel("exit")}>Open exit case</Button>
        </div>} />
      {notice && <p role="status" className="text-sm text-green-700">{notice}</p>}
      <nav aria-label="Offboarding views" className="flex flex-wrap gap-1 border-b border-line pb-2">
        {tabs.map((item) => <Button key={item} variant={tab === item ? "primary" : "secondary"}
          aria-current={tab === item ? "page" : undefined} onClick={() => setTab(item)}>{item}</Button>)}
      </nav>
      {tab === "Templates" && <Card className="space-y-3">
        <h2 className="font-semibold">Offboarding templates</h2>
        {templates.isPending && <p role="status">Loading templates…</p>}
        {templates.isError && <p role="alert">Couldn’t load templates. <Button onClick={() => void templates.refetch()}>Retry</Button></p>}
        {templates.data?.length === 0 && <p className="text-sm text-muted">Create a reusable checklist for employee departures.</p>}
        <div className="divide-y divide-line">
          {templates.data?.map((template) => <details key={template.id} className="py-3">
            <summary className="cursor-pointer text-sm font-semibold">{template.name} <span className="ml-2 font-normal text-muted">{template.items.length} tasks · {template.assigned} assigned</span></summary>
            <ul className="ml-5 mt-2 list-disc text-sm">{template.items.map((item, index) =>
              <li key={index}>{groups[item.group]} · {item.title}</li>,
            )}</ul>
          </details>)}
        </div>
      </Card>}
      {tab === "Reports" && <>
        {report.isPending && <p role="status">Loading report…</p>}
        {report.isError && <p role="alert">Couldn’t load the report. <Button onClick={() => void report.refetch()}>Retry</Button></p>}
        {report.data && <>
          <div className="grid gap-3 sm:grid-cols-3">
            {(["open", "completed", "cancelled"] as const).map((key) => <Card key={key}><p className="capitalize text-sm text-muted">{key} cases</p><p className="text-xl font-bold">{report.data?.[key]}</p></Card>)}
          </div>
          <Card><h2 className="mb-3 font-semibold">Task progress for open cases</h2>
            <dl className="divide-y divide-line">{Object.entries(groups).map(([key, label]) => {
              const row = report.data?.groups.find((item) => item.group === key);
              return <div key={key} className="flex justify-between gap-2 py-2 text-sm"><dt>{label}</dt><dd>{row?.completed ?? 0} of {row?.tasks ?? 0} complete</dd></div>;
            })}</dl>
          </Card>
        </>}
      </>}
      {tab === "Exit Cases" && <Card className="min-w-0">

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
                    <td className="p-3"><Link className={buttonClass("secondary", "sm")} href={`/dashboard/hr/offboarding/${item.id}`}>View case</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && (data.next || data.previous) && <Pagination page={page} count={data.count} hasNext={!!data.next} hasPrevious={!!data.previous} noun="exit cases" onPageChange={setPage} />}
      </Card>}
      {panel && (
        <Modal title={panel === "template" ? "New offboarding template" : "Open exit case"}
          onClose={() => { if (!pending) setPanel(undefined); }}>
            <form className="space-y-4" onSubmit={submit}>
              {panel === "template" ? (
                <>
                  <label className="block text-sm">Template name<Input name="name" required maxLength={150} /></label>
                  <p className="text-sm text-muted">Enter one task per line under the relevant team.</p>
                  {Object.entries(groups).map(([key, label]) => <label key={key} className="block text-sm">
                    {label}<Textarea name={key} rows={2} />
                  </label>)}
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
        </Modal>
      )}
    </div>
  );
}
