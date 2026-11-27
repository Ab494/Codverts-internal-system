"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Field, Input, Select } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { EMPLOYMENT_TYPE_LABELS } from "@/lib/team-api";
import { DAY_COUNT_LABELS, fetchLeavePolicies, saveLeavePolicy, type DayCount, type LeavePolicyType } from "@/lib/time-off-api";
import { useCan } from "@/lib/use-can";

function todayInNairobi() {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Africa/Nairobi", year: "numeric", month: "2-digit", day: "2-digit",
  }).format(new Date());
}

function PolicyEditor({ item, onClose, onSaved }: {
  item?: LeavePolicyType;
  onClose: () => void;
  onSaved: (name: string) => void;
}) {
  const existingRule = item?.rules.find((rule) => rule.effective_from <= todayInNairobi()) ?? item?.rules[0];
  const [name, setName] = useState(item?.name ?? "");
  const [active, setActive] = useState(item?.is_active ?? true);
  const [date, setDate] = useState(todayInNairobi);
  const [dayCount, setDayCount] = useState<DayCount>(existingRule?.day_count ?? "calendar");
  const [types, setTypes] = useState(existingRule?.employment_types ?? []);
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: () => saveLeavePolicy(item?.code, {
      name: name.trim(), is_active: active,
      rule: { effective_from: date, day_count: dayCount, employment_types: types },
    }),
    meta: { silent: true },
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["leave-policies"] });
      onSaved(name.trim());
    },
  });

  function toggleType(value: string) {
    setTypes((selected) => selected.includes(value)
      ? selected.filter((type) => type !== value)
      : [...selected, value]);
  }

  return (
    <Modal title={item ? "Update leave policy" : "Add leave type"}
      onClose={() => { if (!save.isPending) onClose(); }}>
      <form className="space-y-4" onSubmit={(event) => {
        event.preventDefault();
        if (!save.isPending && name.trim()) save.mutate();
      }}>
        <Field label="Leave type name">
          <Input aria-label="Leave type name" autoFocus required maxLength={80} value={name}
            onChange={(event) => setName(event.target.value)} />
        </Field>
        <Field label="Rule applies from">
          <Input type="date" aria-label="Rule applies from" required value={date}
            onChange={(event) => setDate(event.target.value)} />
        </Field>
        <Field label="How to count days">
          <Select aria-label="How to count days" value={dayCount}
            onChange={(event) => setDayCount(event.target.value as DayCount)}>
            {Object.entries(DAY_COUNT_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </Select>
        </Field>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium text-ink">Who can use this leave type?</legend>
          <p className="text-sm text-muted">Leave all boxes unchecked to include every employment type.</p>
          <div className="grid gap-2 sm:grid-cols-2">
            {Object.entries(EMPLOYMENT_TYPE_LABELS).map(([value, label]) => (
              <label key={value} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={types.includes(value)} onChange={() => toggleType(value)} /> {label}
              </label>
            ))}
          </div>
        </fieldset>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={active} onChange={(event) => setActive(event.target.checked)} />
          Available for new requests
        </label>
        {save.error && <p role="alert" className="text-sm text-red-700">{firstError(save.error)}</p>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" disabled={save.isPending} onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={save.isPending}>{save.isPending ? "Saving…" : "Save policy"}</Button>
        </div>
      </form>
    </Modal>
  );
}

export default function LeavePoliciesPage() {
  const { can, ready } = useCan();
  const allowed = can("people.manage_leave_policy");
  const policies = useQuery({
    queryKey: ["leave-policies", "manage"],
    queryFn: ({ signal }) => fetchLeavePolicies(signal),
    enabled: allowed,
  });
  const [editing, setEditing] = useState<LeavePolicyType | "new">();
  const [notice, setNotice] = useState("");

  return (
    <div className="mx-auto max-w-5xl p-4 sm:p-8">
      <PageHeader title="Leave policies" description="Set up the leave types employees can request and choose how days are counted."
        actions={allowed && <Button onClick={() => setEditing("new")}>Add leave type</Button>} />
      {notice && <p role="status" className="mb-3 text-sm text-green-800">{notice}</p>}
      {ready && !allowed ? <EmptyState title="You don’t have access to manage leave policies" />
        : policies.isError ? (
          <EmptyState title="Couldn’t load leave policies" description={firstError(policies.error)}
            action={<Button variant="secondary" onClick={() => void policies.refetch()}>Try again</Button>} />
        ) : policies.isPending ? <Skeleton className="h-28 w-full" />
          : policies.data?.length ? (
            <div className="grid gap-4 lg:grid-cols-2">
              {policies.data.map((item) => (
                <Card key={item.code}>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="font-semibold text-ink">{item.name}</h2>
                      <StatusBadge status={item.is_active ? "active" : "inactive"} />
                    </div>
                    <Button variant="secondary" size="sm" onClick={() => setEditing(item)}>Edit policy</Button>
                  </div>
                  <dl className="mt-3 space-y-2 text-sm">
                    {item.rules.map((rule) => (
                      <div key={rule.effective_from} className="border-t border-line pt-2">
                        <dt className="font-medium text-ink">{rule.effective_from === "1900-01-01" ? "Default rule" : `From ${formatDate(rule.effective_from)}`}</dt>
                        <dd className="text-muted">
                          {DAY_COUNT_LABELS[rule.day_count]} · {rule.employment_types.length
                            ? rule.employment_types.map((type) => EMPLOYMENT_TYPE_LABELS[type] ?? type).join(", ")
                            : "All employment types"}
                        </dd>
                      </div>
                    ))}
                  </dl>
                </Card>
              ))}
            </div>
          ) : <EmptyState title="No leave types yet" />}
      {editing && <PolicyEditor item={editing === "new" ? undefined : editing} onClose={() => setEditing(undefined)}
        onSaved={(name) => {
          setEditing(undefined);
          setNotice(`Leave policy saved for ${name}.`);
        }} />}
    </div>
  );
}
