"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Select } from "@/components/ui/field";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiClient } from "@/lib/api-client";
import { formatDate, initials } from "@/lib/format";

type Trend = { month: string; started: number; completed: number };
type Performance = { id: number; name: string; assigned: number; completed: number };
type Report = {
  assigned: number;
  completed: number;
  trend: Trend[];
  performance: Performance[];
  activity: { id: number; employee: string; template: string; started_on: string; status: string }[];
};
type Option = { id: number; name: string };

const monthLabel = new Intl.DateTimeFormat("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });
const percentage = (done: number, total: number) => total ? Math.round(100 * done / total) : 0;

function exportReport(report: Report, months: string, department: string, template: string) {
  const rows = [
    ["Period", "Department", "Template filter"],
    [`Last ${months} months`, department, template],
    [],
    ["Assigned", "Completed", "Outstanding", "Completion rate"],
    [report.assigned, report.completed, report.assigned - report.completed, `${percentage(report.completed, report.assigned)}%`],
    [],
    ["Month", "Started", "Completed"],
    ...report.trend.map((row) => [row.month.slice(0, 7), row.started, row.completed]),
    [],
    ["Template", "Assigned", "Completed", "Completion rate"],
    ...report.performance.map((row) => [row.name, row.assigned, row.completed, `${percentage(row.completed, row.assigned)}%`]),
    [],
    ["Recent employee", "Template", "Started on", "Status"],
    ...report.activity.map((row) => [row.employee, row.template, row.started_on, row.status.replaceAll("_", " ")]),
  ];
  const csv = rows.map((row) => row.map((value) => {
    const raw = String(value);
    const safe = /^[\s\uFEFF]*[=+\-@]|^[\t\r\n]/.test(raw) ? "'" + raw : raw;
    return '"' + safe.replaceAll('"', '""') + '"';
  }).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "onboarding-report.csv";
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function OnboardingReports({ templates }: { templates: Option[] }) {
  const [months, setMonths] = useState("3");
  const [department, setDepartment] = useState("");
  const [template, setTemplate] = useState("");
  const departments = useQuery({
    queryKey: ["onboarding", "departments"],
    queryFn: async ({ signal }) => (await apiClient.get<Option[]>("/people/onboarding/departments/", { signal })).data,
  });
  const report = useQuery({
    queryKey: ["onboarding", "report", months, department, template],
    queryFn: async ({ signal }) => (await apiClient.get<Report>("/people/onboarding/report/", {
      signal,
      params: { months, department: department || undefined, template: template || undefined },
    })).data,
  });
  const data = report.data;
  const percent = data ? percentage(data.completed, data.assigned) : 0;
  const step = data ? Math.max(1, Math.ceil(Math.max(...data.trend.flatMap((row) => [row.started, row.completed])) / 3)) : 1;

  return (
    <section className="min-w-0 space-y-4" aria-label="Onboarding reports">
      <Card className="grid items-end gap-3 p-4 sm:grid-cols-2 xl:grid-cols-[1fr_1fr_1fr_auto]">
        <label className="grid gap-1 text-sm font-semibold" htmlFor="report-period">Report period
          <Select id="report-period" value={months} onChange={(event) => setMonths(event.target.value)}>
            <option value="3">Last 3 months</option><option value="6">Last 6 months</option><option value="12">Last 12 months</option>
          </Select>
        </label>
        <label className="grid gap-1 text-sm font-semibold" htmlFor="report-department">Department
          <Select id="report-department" value={department} onChange={(event) => setDepartment(event.target.value)}>
            <option value="">All departments</option>{departments.data?.map((option) => <option key={option.id} value={option.id}>{option.name}</option>)}
          </Select>
        </label>
        <label className="grid gap-1 text-sm font-semibold" htmlFor="report-template">Template
          <Select id="report-template" value={template} onChange={(event) => setTemplate(event.target.value)}>
            <option value="">All templates</option>{templates.map((option) => <option key={option.id} value={option.id}>{option.name}</option>)}
          </Select>
        </label>
        <Button disabled={!data} onClick={() => {
          if (data) exportReport(data, months, departments.data?.find((option) => String(option.id) === department)?.name ?? "All departments",
            templates.find((option) => String(option.id) === template)?.name ?? "All templates");
        }}><Download size={16} /> Export report</Button>
      </Card>
      {departments.isError && <p role="alert">Couldn’t load departments. <Button size="sm" onClick={() => void departments.refetch()}>Retry</Button></p>}
      {report.isPending && <p role="status">Loading report…</p>}
      {report.isError && <p role="alert">Couldn’t load the report. <Button size="sm" onClick={() => void report.refetch()}>Retry</Button></p>}
      {data && (
        <>
          <div className="grid gap-4 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
            <Card>
              <h2 className="font-semibold">Onboarding completion</h2>
              <div className="mt-4 flex flex-wrap items-center justify-center gap-5 sm:gap-10">
                <div className="grid size-32 place-items-center rounded-full" style={{ background: `conic-gradient(#16a34a ${percent}%, #e2e8f0 0)` }}>
                  <div className="grid size-24 place-content-center rounded-full bg-surface text-center">
                    <strong className="text-xl">{percent}%</strong><span className="text-xs text-muted">Completion</span>
                  </div>
                </div>
                <ul className="space-y-3 text-sm">
                  <li className="flex items-center gap-2"><span className="size-3 rounded bg-green-600" />Completed ({data.completed})</li>
                  <li className="flex items-center gap-2"><span className="size-3 rounded bg-slate-200" />In progress ({data.assigned - data.completed})</li>
                </ul>
              </div>
            </Card>
            <Card className="min-w-0">
              <h2 className="font-semibold">Monthly trend</h2>
              <div className="mt-2 flex justify-end gap-3 text-xs">
                <span className="flex items-center gap-1"><span className="size-3 rounded bg-sky-300" /> Started</span>
                <span className="flex items-center gap-1"><span className="size-3 rounded bg-green-600" /> Completed</span>
              </div>
              <div className="mt-3 min-w-0 overflow-x-auto">
                <div className="grid grid-cols-[2rem_1fr]" style={{ minWidth: data.trend.length * 58 }}>
                  <div className="flex h-24 flex-col justify-between text-xs text-muted" aria-hidden="true">
                    {[3, 2, 1, 0].map((tick) => <span key={tick}>{tick * step}</span>)}
                  </div>
                  <div>
                    <div className="relative flex h-24 items-end gap-2">
                      <div className="pointer-events-none absolute inset-0 flex flex-col justify-between" aria-hidden="true">
                        {[3, 2, 1, 0].map((tick) => <div key={tick} className="border-t border-line" />)}
                      </div>
                      {data.trend.map((row) => (
                        <div key={row.month} role="img" aria-label={`${monthLabel.format(new Date(row.month))}: ${row.started} started, ${row.completed} completed`}
                          className="relative flex h-full flex-1 items-end justify-center gap-1" title={`${row.started} started, ${row.completed} completed`}>
                          <span className="w-2/5 rounded-t bg-sky-300" style={{ height: `${row.started / (3 * step) * 100}%` }} />
                          <span className="w-2/5 rounded-t bg-green-600" style={{ height: `${row.completed / (3 * step) * 100}%` }} />
                        </div>
                      ))}
                    </div>
                    <div className="mt-1 flex gap-2 text-center text-xs">{data.trend.map((row) => <span key={row.month} className="flex-1">{monthLabel.format(new Date(row.month))}</span>)}</div>
                  </div>
                </div>
              </div>
            </Card>
          </div>
          <div className="grid gap-4 xl:grid-cols-2">
            <Card className="min-w-0">
              <h2 className="mb-3 font-semibold">Template performance</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-gray-100"><tr>{["Template", "Assigned", "Completed", "Completion rate"].map((label) => <th key={label} scope="col" className="p-2">{label}</th>)}</tr></thead>
                  <tbody className="divide-y divide-line">
                    {data.performance.map((row) => <tr key={row.id}><td className="p-2 font-medium">{row.name}</td><td className="p-2">{row.assigned}</td><td className="p-2">{row.completed}</td><td className="p-2">{percentage(row.completed, row.assigned)}%</td></tr>)}
                    {!data.performance.length && <tr><td colSpan={4} className="p-3 text-muted">No assignments match these filters.</td></tr>}
                  </tbody>
                </table>
              </div>
            </Card>
            <Card className="min-w-0">
              <h2 className="mb-3 font-semibold">Recent onboarding activity</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-gray-100"><tr>{["Employee", "Template", "Started on", "Status"].map((label) => <th key={label} scope="col" className="p-2">{label}</th>)}</tr></thead>
                  <tbody className="divide-y divide-line">
                    {data.activity.map((row) => <tr key={row.id}>
                      <td className="p-2 font-medium"><div className="flex items-center gap-2"><span className="rounded-full bg-violet-100 px-1.5 py-1">{initials(row.employee)}</span>{row.employee}</div></td>
                      <td className="p-2">{row.template}</td><td className="p-2">{formatDate(row.started_on)}</td><td className="p-2"><StatusBadge status={row.status} className="whitespace-nowrap rounded-full" /></td>
                    </tr>)}
                    {!data.activity.length && <tr><td colSpan={4} className="p-3 text-muted">No recent onboarding activity.</td></tr>}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>
        </>
      )}
    </section>
  );
}
