"use client";

import { useDeferredValue, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { DataTable, type Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Explain } from "@/components/ui/explain";
import { Field, Input } from "@/components/ui/field";
import { PageHeader } from "@/components/ui/page-header";
import { Pagination } from "@/components/ui/pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchAttendance, type AttendanceEntry } from "@/lib/attendance-api";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { useCan } from "@/lib/use-can";

import { AttendanceEditor } from "./attendance-editor";

function localDate(stamp: string) {
  return formatDate(`${stamp.slice(0, 10)}T12:00:00`);
}

function clockTime(stamp: string) {
  return stamp.slice(17, 19) === "00" ? stamp.slice(11, 16) : stamp.slice(11, 19);
}

function elapsed(seconds: number) {
  const units = [
    [Math.floor(seconds / 3600), "hour"],
    [Math.floor(seconds % 3600 / 60), "minute"],
    [seconds % 60, "second"],
  ] as const;
  return units.filter(([value]) => value > 0)
    .map(([value, name]) => `${value} ${name}${value === 1 ? "" : "s"}`).join(" ") || "0 seconds";
}

function HoursWorked({ entry }: { entry: AttendanceEntry }) {
  return (
    <Explain value={elapsed(entry.duration_seconds)} steps={[
      `Clock-in was ${clockTime(entry.started_at)} on ${localDate(entry.started_at)}.`,
      `Clock-out was ${clockTime(entry.ended_at)} on ${localDate(entry.ended_at)}.`,
      "The hours worked are the time between clock-in and clock-out.",
    ]} />
  );
}

export default function AttendancePage() {
  const { can, ready } = useCan();
  const allowed = can("people.manage_attendance");
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [date, setDate] = useState("");
  const deferredSearch = useDeferredValue(search);
  const [editing, setEditing] = useState<AttendanceEntry | "new">();
  const [notice, setNotice] = useState("");
  const client = useQueryClient();
  const entries = useQuery({
    queryKey: ["attendance", "entries", page, deferredSearch, date],
    queryFn: ({ signal }) => fetchAttendance(page, deferredSearch, date, signal),
    enabled: allowed,
  });

  function clearFilters() {
    setSearch("");
    setDate("");
    setPage(1);
  }

  function editButton(entry: AttendanceEntry) {
    return (
      <Button variant="secondary" size="sm" className="min-h-11"
        aria-label={`Edit attendance for ${entry.employee_name || entry.employee_code}, ${localDate(entry.started_at)}`}
        onClick={() => setEditing(entry)}>Edit</Button>
    );
  }

  const columns: Column<AttendanceEntry>[] = [
    {
      header: "Employee", cell: (entry) => (
        <>
          <p className="font-medium text-ink">{entry.employee_name || entry.employee_code}</p>
          {entry.employee_name && <p className="text-xs text-muted">{entry.employee_code}</p>}
        </>
      ),
    },
    { header: "Date", cell: (entry) => localDate(entry.started_at) },
    { header: "Clock-in", cell: (entry) => clockTime(entry.started_at) },
    { header: "Clock-out", cell: (entry) => (
      <>
        <p>{clockTime(entry.ended_at)}</p>
        {entry.started_at.slice(0, 10) !== entry.ended_at.slice(0, 10) && (
          <p className="text-xs text-muted">{localDate(entry.ended_at)}</p>
        )}
      </>
    ) },
    { header: "Hours worked", cell: (entry) => <HoursWorked entry={entry} /> },
    { header: "Source", cell: (entry) => entry.source_label },
    { header: "Action", cell: editButton },
  ];
  const result = entries.data;

  return (
    <div className="mx-auto max-w-7xl p-4 sm:p-8">
      <PageHeader title="Attendance" description="Employees clock in and out in Connecteam. Use manual entries for exceptions. Times are shown in Nairobi time."
        actions={allowed && <Button className="min-h-11" onClick={() => setEditing("new")}>Add manual entry</Button>} />
      {notice && <p role="status" className="mb-3 text-sm text-green-800">{notice}</p>}
      {ready && !allowed ? <EmptyState title="You don’t have access to manage attendance" />
        : entries.isError ? (
          <EmptyState title="Couldn’t load attendance" description={firstError(entries.error)}
            action={<Button variant="secondary" onClick={() => void entries.refetch()}>Try again</Button>} />
        ) : !ready ? <Skeleton className="h-28 w-full" />
          : (
            <Card>
              <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:max-w-xl">
                <Field label="Search employees">
                  <Input type="search" aria-label="Search employees" placeholder="Name or employee ID"
                    value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
                </Field>
                <Field label="Date">
                  <Input type="date" aria-label="Filter by date" value={date}
                    onChange={(event) => { setDate(event.target.value); setPage(1); }} />
                </Field>
              </div>
              {entries.isPending ? <Skeleton className="h-28 w-full" />
                : result?.results.length ? (
                  <>
                    <div className="hidden lg:block">
                      <DataTable columns={columns} rows={result.results} rowKey={(entry) => entry.id} />
                    </div>
                    <ul className="divide-y divide-line rounded-card border border-line lg:hidden">
                      {result.results.map((entry) => (
                        <li key={entry.id} className="p-3 text-sm">
                          <p className="font-medium text-ink">{entry.employee_name || entry.employee_code}</p>
                          <p className="text-muted">{localDate(entry.started_at)}</p>
                          <p className="mt-1">Clock-in {clockTime(entry.started_at)} · Clock-out {clockTime(entry.ended_at)}</p>
                          {entry.started_at.slice(0, 10) !== entry.ended_at.slice(0, 10) && (
                            <p className="text-muted">Clock-out date {localDate(entry.ended_at)}</p>
                          )}
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <div><HoursWorked entry={entry} /><p className="text-muted">{entry.source_label}</p></div>
                            {editButton(entry)}
                          </div>
                        </li>
                      ))}
                    </ul>
                  </>
                ) : deferredSearch.trim() || date ? (
                  <EmptyState title="No entries match your filters"
                    action={<Button variant="secondary" onClick={clearFilters}>Clear filters</Button>} />
                ) : <EmptyState title="No attendance recorded yet" description="Use Add manual entry to record a missed clock-in or clock-out." />}
              {result && (result.next || result.previous) && (
                <Pagination page={page} count={result.count} noun="entries" onPageChange={setPage}
                  hasNext={!!result.next} hasPrevious={!!result.previous} />
              )}
            </Card>
          )}
      {editing && <AttendanceEditor entry={editing === "new" ? undefined : editing} onClose={() => setEditing(undefined)}
        onSaved={(name) => {
          setNotice(`Attendance saved for ${name}.`);
          setEditing(undefined);
          clearFilters();
          void client.invalidateQueries({ queryKey: ["attendance", "entries"] });
        }} />}
    </div>
  );
}
