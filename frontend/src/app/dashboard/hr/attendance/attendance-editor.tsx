"use client";

import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { fetchAttendanceEmployees, saveAttendance, type AttendanceEntry } from "@/lib/attendance-api";
import { firstError } from "@/lib/errors";

function today() {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Africa/Nairobi", year: "numeric", month: "2-digit", day: "2-digit",
  }).format(new Date());
}

function inputTime(stamp?: string) {
  const time = stamp?.slice(11).split(/[+-]|Z/)[0] ?? "";
  return time.length === 8 && time.endsWith(":00") ? time.slice(0, 5) : time;
}

export function AttendanceEditor({ entry, onClose, onSaved }: {
  entry?: AttendanceEntry;
  onClose: () => void;
  onSaved: (name: string) => void;
}) {
  const [employee, setEmployee] = useState(entry ? String(entry.employee) : "");
  const [date, setDate] = useState(entry?.started_at.slice(0, 10) ?? today());
  const [inTime, setInTime] = useState(inputTime(entry?.started_at));
  const [outTime, setOutTime] = useState(inputTime(entry?.ended_at));
  const [outDate, setOutDate] = useState(entry?.ended_at.slice(0, 10) ?? "");
  const [separateDate, setSeparateDate] = useState(!!entry && entry.started_at.slice(0, 10) !== entry.ended_at.slice(0, 10));
  const employees = useQuery({
    queryKey: ["attendance", "employees"],
    queryFn: ({ signal }) => fetchAttendanceEmployees(signal),
  });
  const selected = employees.data?.find((item) => String(item.id) === employee);
  const save = useMutation({
    mutationFn: () => saveAttendance(entry?.id, {
      employee: Number(employee),
      started_at: `${date}T${inTime}`,
      ended_at: `${separateDate ? outDate : date}T${outTime}`,
    }),
    meta: { silent: true },
    onSuccess: () => onSaved(selected?.name || selected?.employee_id || "employee"),
  });

  function close() {
    if (!save.isPending) onClose();
  }

  return (
    <Modal title={entry ? "Edit attendance" : "Add manual entry"} onClose={close}>
      <form className="space-y-4" onSubmit={(event) => {
        event.preventDefault();
        if (selected && !save.isPending) save.mutate();
      }}>
        <Field label="Employee">
          <Select aria-label="Employee" autoFocus disabled={employees.isPending} required value={employee}
            onChange={(event) => setEmployee(event.target.value)}>
            <option value="">{employees.isPending ? "Loading employees…" : "Choose an employee"}</option>
            {employees.data?.map((item) => (
              <option key={item.id} value={item.id}>{item.name ? `${item.name} · ${item.employee_id}` : item.employee_id}</option>
            ))}
          </Select>
          {employees.isError && <Button variant="secondary" size="sm" onClick={() => void employees.refetch()}>Retry loading employees</Button>}
          {employees.data?.length === 0 && <p className="mt-1 text-sm text-muted">Add an employee in People before recording attendance.</p>}
        </Field>
        <Field label="Date">
          <Input aria-label="Date" type="date" required value={date} onChange={(event) => setDate(event.target.value)} />
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Clock-in">
            <Input aria-label="Clock-in" type="time" step={entry ? "any" : 60} required value={inTime}
              onChange={(event) => setInTime(event.target.value)} />
          </Field>
          <Field label="Clock-out">
            <Input aria-label="Clock-out" type="time" step={entry ? "any" : 60} required value={outTime}
              onChange={(event) => setOutTime(event.target.value)} />
          </Field>
        </div>
        <label className="flex items-center gap-2 text-sm text-ink">
          <input type="checkbox" checked={separateDate} onChange={(event) => {
            if (event.target.checked && date && !outDate) {
              const next = new Date(`${date}T00:00:00Z`);
              next.setUTCDate(next.getUTCDate() + 1);
              setOutDate(next.toISOString().slice(0, 10));
            }
            setSeparateDate(event.target.checked);
          }} />
          Clock-out is on another date
        </label>
        {separateDate && (
          <Field label="Clock-out date">
            <Input aria-label="Clock-out date" type="date" min={date} required value={outDate}
              onChange={(event) => setOutDate(event.target.value)} />
          </Field>
        )}
        <p className="text-sm text-muted">Enter times in Nairobi time.</p>
        {save.error && <p role="alert" className="text-sm text-red-700">{firstError(save.error)}</p>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" disabled={save.isPending} onClick={close}>Cancel</Button>
          <Button type="submit" disabled={save.isPending || !selected}>{save.isPending ? "Saving…" : "Save attendance"}</Button>
        </div>
      </form>
    </Modal>
  );
}
