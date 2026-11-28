"use client";

import Link from "next/link";
import { useDeferredValue, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Badge } from "@/components/ui/badge";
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

type Summary = { active: number; awaiting_clearance: number; completed: number; overdue: number; today: string };
const metrics = [
  { key: "active", label: "Active exit cases", tone: "text-blue-800" },
  { key: "awaiting_clearance", label: "Awaiting clearance", tone: "text-amber-800" },
  { key: "completed", label: "Completed", tone: "text-green-800" },
  { key: "overdue", label: "Overdue", tone: "text-red-800" },
] as const;
const defaultFilters = { search: "", department: "", status: "", period: "", date_from: "", date_to: "" };

export default function OffboardingPage() {
  const { can, ready } = useCan();
  const allowed = can("people.manage_offboarding");
  const client = useQueryClient();
  const [panel, setPanel] = useState<"template" | "exit">();
  const [tab, setTab] = useState<Tab>("Exit Cases");
  const [page, setPage] = useState(1);
  const [notice, setNotice] = useState("");
  const [filters, setFilters] = useState(defaultFilters);
  const search = useDeferredValue(filters.search.trim());
  const customDates = filters.period === "custom";
  const invalidDates = customDates && filters.date_from && filters.date_to && filters.date_from > filters.date_to;
  const params = {
    page, search: search || undefined, department: filters.department || undefined,
    status: filters.status || undefined, period: customDates ? undefined : filters.period || undefined,
    date_from: customDates ? filters.date_from || undefined : undefined,
    date_to: customDates ? filters.date_to || undefined : undefined,
  };
  const filtered = Boolean(params.search || params.department || params.status || params.period || params.date_from || params.date_to);

  function setFilter(key: keyof typeof filters, value: string) {
    setFilters((previous) => ({ ...previous, [key]: value }));
    setPage(1);
  }

  const exits = useQuery({
    queryKey: ["offboarding", "exits", params],
    queryFn: async ({ signal }) => (await apiClient.get<PaginatedResponse<ExitCase>>(endpoint, { signal, params })).data,
    enabled: allowed && tab === "Exit Cases" && !invalidDates,
  });
  const summary = useQuery({
    queryKey: ["offboarding", "summary"],
    queryFn: async ({ signal }) => (await apiClient.get<Summary>(endpoint + "summary/", { signal })).data,
    enabled: allowed,
  });
  const departments = useQuery({
    queryKey: ["offboarding", "departments"],
    queryFn: async ({ signal }) => (await apiClient.get<{ id: number; name: string }[]>(endpoint + "departments/", { signal })).data,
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
  const data = invalidDates ? undefined : exits.data;
  const firstRow = data?.results.length
    ? (data.next ? (page - 1) * data.results.length : data.count - data.results.length) + 1
    : 0;
  const lastRow = firstRow && data ? firstRow + data.results.length - 1 : 0;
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
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        {metrics.map(({ key, label, tone }) => <Card key={key} className="min-w-0 p-4">
          <p className="text-sm font-medium">{label}</p>
          <p className={`mt-1 text-xl font-bold ${tone}`}>{summary.data?.[key] ?? "–"}</p>
        </Card>)}
      </div>
      {summary.isError && <p role="alert" className="text-sm">Couldn’t load exit case totals. <Button size="sm" onClick={() => void summary.refetch()}>Retry</Button></p>}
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
      {tab === "Exit Cases" && <Card className="min-w-0 space-y-4 p-4">
        <div aria-label="Filter exit cases" role="group" className="grid items-end gap-3 sm:grid-cols-2 xl:grid-cols-[1.25fr_1fr_1fr_1fr]">
          <div className="space-y-1">
            <label htmlFor="exit-search" className="block text-xs font-semibold">Employee</label>
            <Input id="exit-search" type="search" maxLength={150} placeholder="Search employee…" value={filters.search}
              onChange={(event) => setFilter("search", event.target.value)} />
          </div>
          <div className="space-y-1">
            <label htmlFor="exit-department-filter" className="block text-xs font-semibold">Department</label>
            <Select id="exit-department-filter" value={filters.department} onChange={(event) => setFilter("department", event.target.value)}>
              <option value="">All departments</option>
              {departments.data?.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </div>
          <div className="space-y-1">
            <label htmlFor="exit-status-filter" className="block text-xs font-semibold">Status</label>
            <Select id="exit-status-filter" value={filters.status} onChange={(event) => setFilter("status", event.target.value)}>
              <option value="">All statuses</option>
              <option value="active">Active</option>
              <option value="awaiting_clearance">Awaiting clearance</option>
              <option value="completed">Completed</option>
              <option value="overdue">Overdue</option>
              <option value="cancelled">Cancelled</option>
            </Select>
          </div>
          <div className="space-y-1">
            <label htmlFor="exit-period-filter" className="block text-xs font-semibold">Last working day</label>
            <Select id="exit-period-filter" value={filters.period} onChange={(event) => setFilter("period", event.target.value)}>
              <option value="">Any date</option>
              <option value="last_3_months">Last 3 months</option>
              <option value="next_30_days">Next 30 days</option>
              <option value="custom">Custom date range</option>
            </Select>
          </div>
        </div>
        {customDates && <div className="grid gap-3 sm:grid-cols-2">
          <label className="block text-xs font-semibold">From<Input type="date" value={filters.date_from} onChange={(event) => setFilter("date_from", event.target.value)} /></label>
          <label className="block text-xs font-semibold">To<Input type="date" value={filters.date_to} onChange={(event) => setFilter("date_to", event.target.value)} /></label>
        </div>}
        {invalidDates && <p role="alert" className="text-sm text-red-700">The start date must be on or before the end date.</p>}
        {departments.isError && <p role="alert" className="text-sm">Couldn’t load departments. <Button size="sm" onClick={() => void departments.refetch()}>Retry</Button></p>}
        {exits.isPending && !invalidDates && <p role="status">Loading exit cases…</p>}
        {exits.isError && !invalidDates && <p role="alert">Couldn’t load exit cases. <Button onClick={() => void exits.refetch()}>Retry</Button></p>}
        {data && (
          <div className="relative overflow-x-auto rounded-card border border-line" role="region" aria-label="Exit cases" tabIndex={0}>
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead className="bg-gray-100 text-xs">
                <tr>{["Employee", "Department", "Exit reason", "Last working day", "Progress", "Status", "Action"].map((heading) => <th key={heading} scope="col" className="px-3 py-2.5">{heading}</th>)}</tr>
              </thead>
              <tbody className="divide-y divide-line">
                {!data.results.length && <tr><td colSpan={7} className="p-5 text-center text-muted">{filtered ? "No exit cases match these filters." : "No exit cases yet. Create a template, then open an exit case."}</td></tr>}
                {data.results.map((item) => {
                  const total = item.tasks.length;
                  const done = item.tasks.filter((task) => task.completed_at).length;
                  const percent = total ? Math.round(100 * done / total) : 0;
                  const awaiting = item.status === "open" && total > 0 && item.tasks.every((task) => !task.required || task.completed_at);
                  const overdue = item.status === "open" && !!summary.data && item.last_working_day < summary.data.today;
                  return (
                    <tr key={item.id}>
                      <td className="px-3 py-2.5 font-semibold">{item.employee_name}</td>
                      <td className="px-3 py-2.5">{item.department || "Unassigned"}</td>
                      <td className="max-w-48 px-3 py-2.5"><p className="truncate" title={item.reason || undefined}>{item.reason || "Not recorded"}</p></td>
                      <td className="whitespace-nowrap px-3 py-2.5">{formatDate(item.last_working_day)}</td>
                      <td className="px-3 py-2.5"><div className="flex min-w-24 items-center gap-2">
                        <progress aria-label={`Checklist progress for ${item.employee_name}`} value={done} max={total || 1} className="h-2 w-full max-w-32 overflow-hidden rounded-full accent-emerald-600" />
                        <span className="text-xs font-medium">{percent}%</span>
                      </div></td>
                      <td className="px-3 py-2.5"><div className="flex flex-wrap gap-1">
                        {awaiting && <Badge tone="warning" className="whitespace-nowrap">Awaiting clearance</Badge>}
                        {overdue && <StatusBadge status="overdue" />}
                        {!awaiting && !overdue && <StatusBadge status={item.status === "open" ? "in_progress" : item.status} className="whitespace-nowrap" />}
                      </div></td>
                      <td className="whitespace-nowrap px-3 py-2.5"><Link className={buttonClass("secondary", "sm")} href={`/dashboard/hr/offboarding/${item.id}`}>View case</Link></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        {data && <Pagination page={page} count={data.count} hasNext={!!data.next} hasPrevious={!!data.previous} noun="exit cases"
          summary={<span>Showing {firstRow ? `${firstRow} to ${lastRow}` : "0"} of {data.count} {data.count === 1 ? "result" : "results"}</span>}
          onPageChange={setPage} />}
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
