"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { DataTable, type Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Field, Input, Select } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { EMPLOYMENT_TYPE_LABELS } from "@/lib/team-api";
import { DAY_COUNT_LABELS, fetchLeavePolicies, saveLeavePolicy, type DayCount, type LeavePolicyType, type LeaveRule } from "@/lib/time-off-api";
import { useCan } from "@/lib/use-can";

function todayInNairobi() {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Africa/Nairobi", year: "numeric", month: "2-digit", day: "2-digit",
  }).format(new Date());
}

function effectiveDateLabel(rule: LeaveRule) {
  return rule.effective_from === "1900-01-01" ? "Default rule" : formatDate(rule.effective_from);
}

function eligibilityLabel(rule: LeaveRule) {
  return rule.employment_types.length
    ? rule.employment_types.map((type) => EMPLOYMENT_TYPE_LABELS[type] ?? type).join(", ")
    : "All employment types";
}

function allowanceLabel(rule: LeaveRule) {
  const days = rule.annual_allowance_days;
  return days == null ? "Not set" : `${days} ${days === 1 ? "day" : "days"}`;
}

function RuleHistory({ item, current }: { item: LeavePolicyType; current?: LeaveRule }) {
  if (!item.rules.length) return <span>No rules yet</span>;
  return (
    <details>
      <summary className="cursor-pointer underline decoration-gray-400 underline-offset-4">
        {current ? effectiveDateLabel(current) : "No rule in effect"}
      </summary>
      <dl className="mt-2 space-y-2 text-xs sm:min-w-32">
        {item.rules.map((rule) => (
          <div key={rule.effective_from}>
            <dt className="font-medium text-ink">{effectiveDateLabel(rule)}</dt>
            <dd>{DAY_COUNT_LABELS[rule.day_count]} · {eligibilityLabel(rule)}</dd>
            <dd>Yearly allowance: {allowanceLabel(rule)}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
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
  const [allowance, setAllowance] = useState(existingRule?.annual_allowance_days?.toString() ?? "");
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: () => saveLeavePolicy(item?.code, {
      name: name.trim(), is_active: active,
      rule: {
        effective_from: date, day_count: dayCount, employment_types: types,
        annual_allowance_days: allowance === "" ? null : Number(allowance),
      },
    }),
    meta: { silent: true },
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["leave-policies"] });
      void client.invalidateQueries({ queryKey: ["time-off"] });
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
        <Field label="Yearly allowance (days)">
          <Input type="number" aria-label="Yearly allowance (days)" aria-describedby="leave-allowance-hint"
            min={0} step={1} value={allowance} onChange={(event) => setAllowance(event.target.value)} />
          <p id="leave-allowance-hint" className="mt-1 text-sm text-muted">Leave blank if this leave type has no set allowance.</p>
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

  const today = todayInNairobi();
  const currentRule = (item: LeavePolicyType) => item.rules.find((rule) => rule.effective_from <= today);
  const columns: Column<LeavePolicyType>[] = [
    {
      header: "Leave type",
      cell: (item) => (
        <>
          <p className="wrap-anywhere font-medium text-ink">{item.name}</p>
          <div className="mt-1 sm:hidden">
            <RuleHistory item={item} current={currentRule(item)} />
          </div>
        </>
      ),
    },
    {
      header: "How days are counted",
      className: "hidden lg:table-cell",
      cell: (item) => {
        const rule = currentRule(item);
        return rule ? DAY_COUNT_LABELS[rule.day_count] : "Not in effect yet";
      },
    },
    {
      header: "Who can use it",
      className: "hidden lg:table-cell",
      cell: (item) => {
        const rule = currentRule(item);
        return rule ? eligibilityLabel(rule) : "Not in effect yet";
      },
    },
    {
      header: "Yearly allowance",
      className: "hidden xl:table-cell",
      cell: (item) => {
        const rule = currentRule(item);
        return rule ? allowanceLabel(rule) : "Not in effect yet";
      },
    },
    {
      header: "Effective date and rules",
      className: "hidden sm:table-cell",
      cell: (item) => <RuleHistory item={item} current={currentRule(item)} />,
    },
    {
      header: "Status",
      cell: (item) => <StatusBadge status={item.is_active ? "active" : "inactive"} />,
    },
    {
      header: "Action",
      cell: (item) => (
        <Button variant="secondary" size="sm" className="min-h-11" onClick={() => setEditing(item)}
          aria-label={`Edit policy for ${item.name}`}>Edit policy</Button>
      ),
    },
  ];

  return (
    <div className="mx-auto max-w-7xl p-4 sm:p-8">
      <PageHeader title="Leave policies" description="Set up the leave types employees can request and choose how days are counted."
        actions={allowed && <Button onClick={() => setEditing("new")}>Add leave type</Button>} />
      {notice && <p role="status" className="mb-3 text-sm text-green-800">{notice}</p>}
      {ready && !allowed ? <EmptyState title="You don’t have access to manage leave policies" />
        : policies.isError ? (
          <EmptyState title="Couldn’t load leave policies" description={firstError(policies.error)}
            action={<Button variant="secondary" onClick={() => void policies.refetch()}>Try again</Button>} />
        ) : policies.isPending ? <Skeleton className="h-28 w-full" />
          : (
            <Card className="p-2 sm:p-5">
              <DataTable columns={columns} rows={policies.data} rowKey={(item) => item.code}
                emptyTitle="No leave types yet" />
            </Card>
          )}
      {editing && <PolicyEditor item={editing === "new" ? undefined : editing} onClose={() => setEditing(undefined)}
        onSaved={(name) => {
          setEditing(undefined);
          setNotice(`Leave policy saved for ${name}.`);
        }} />}
    </div>
  );
}
