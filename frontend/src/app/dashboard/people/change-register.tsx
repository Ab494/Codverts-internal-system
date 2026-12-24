"use client";

import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, Search } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DataTable, type Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Input, Select } from "@/components/ui/field";
import { Pagination } from "@/components/ui/pagination";
import { changeKinds, type Kind } from "@/lib/employment-change-api";
import { apiClient } from "@/lib/api-client";
import { formatDate } from "@/lib/format";
import { firstError } from "@/lib/errors";
import type { PaginatedResponse } from "@/lib/types";
import css from "./request-panel.module.css";
import styles from "./people.module.css";
import ui from "./workspace.module.css";

export const states = {
  draft: ["Draft", "neutral"], pending: ["Awaiting review", "warning"],
  returned: ["Returned", "warning"], withdrawn: ["Withdrawn", "neutral"],
  rejected: ["Rejected", "danger"], cancelled: ["Cancelled", "neutral"],
  scheduled: ["Scheduled", "info"], due: ["Due to apply", "warning"],
  applied: ["Applied", "success"], blocked: ["Review required", "danger"],
  failed: ["Failed", "danger"],
} as const;

export interface Row {
  request_id: number;
  submission_id: number | null;
  is_owner: boolean;
  review_action: "" | "approve" | "override";
  reference: string;
  employee: number;
  employee_name: string;
  staff_number: string;
  number: number;
  kind: Kind;
  effective_from: string;
  requester_name: string;
  approver_name: string;
  state: keyof typeof states;
}

const columns: Column<Row>[] = [
  { header: "Request", cell: (row) => <div className={ui.identity}>
    <strong>{row.reference}</strong><span>Revision {row.number}</span></div> },
  { header: "Employee", cell: (row) => <div className={ui.identity}>
    <Link className="font-semibold text-brand-800 hover:underline" href={`/dashboard/people/${row.employee}`}>
      {row.employee_name || row.staff_number}</Link>
    {row.employee_name && <span>{row.staff_number}</span>}</div> },
  { header: "Change", cell: (row) => changeKinds[row.kind] },
  { header: "Effective date", cell: (row) => formatDate(row.effective_from + "T12:00:00") },
  { header: "Requested by", cell: (row) => row.requester_name || "Name unavailable" },
  { header: "Status", cell: (row) => {
    const [label, tone] = states[row.state];
    return <Badge solid tone={tone} className="whitespace-nowrap">{label}</Badge>;
  } },
];

interface Props {
  viewer: number;
  editor: boolean;
  reviewer: boolean;
  oversight: boolean;
  navigation: React.ReactNode;
}

const initial = { search: "", state: "", kind: "", scope: "all", page: 1 };

export function ChangeRegister({ viewer, editor, reviewer, oversight, navigation }: Props) {
  const client = useQueryClient();
  const locationKey = ["change-register-location", viewer, editor, reviewer, oversight];
  const [filters, setFilters] = useState(() => client.getQueryData<typeof initial>(locationKey) ?? initial);
  const inbox = useQuery({
    queryKey: ["people", "employment-changes", viewer, "inbox", reviewer],
    enabled: reviewer, gcTime: 0, retry: false,
    queryFn: async ({ signal }) => (await apiClient.get<{ count: number }>(
      "/people/employment-changes/", { params: { scope: "assigned", count_only: 1 }, signal },
    )).data.count,
  });
  function selectScope(scope: string) {
    setFilters((old) => ({ ...old, scope, page: 1, state: scope === "assigned" ? "pending" : "" }));
  }
  const delayed = useDeferredValue(filters);
  const { page, search, kind, state, scope } = delayed;
  const params = { page, search: search.trim() || undefined, kind: kind || undefined, state: state || undefined, scope };
  const query = useQuery({
    queryKey: ["people", "employment-changes", viewer, editor, reviewer, oversight, params],
    queryFn: async ({ signal }) => {
      const { data } = await apiClient.get<PaginatedResponse<Row>>("/people/employment-changes/", { params, signal });
      return data;
    },
    gcTime: 0,
    retry: false,
  });
  const headers: Column<Row>[] = [...columns, {
    header: "Actions",
    cell: (row) => (
      <Link className={css.eye} href={`/dashboard/people/changes/${row.request_id}`}
        aria-label={`View request ${row.reference}`} title="View request" prefetch={false}
        onClick={() => { client.setQueryData(locationKey, delayed); }}>
        <Eye size={18} aria-hidden="true" />
      </Link>
    ),
  }];
  const result = query.isError ? undefined : query.data;
  const filtered = filters.search || filters.state || filters.kind || filters.scope !== "all";
  function change(key: Exclude<keyof typeof initial, "page">, value: string) {
    setFilters((old) => ({ ...old, [key]: value, page: 1 }));
  }

  return (
    <section className={styles.directory} aria-label="Employment changes">
      <header>
        <h1>Employment changes</h1>
        <span aria-live="polite">{result && `${result.count} ${result.count === 1 ? "request" : "requests"}`}</span>
        {reviewer && <Button className="ml-auto" variant="secondary"
          aria-pressed={filters.scope === "assigned"} onClick={() => {
            setFilters(filters.scope === "assigned" ? initial : { ...initial, scope: "assigned", state: "pending" });
          }}>
          Awaiting my review{!inbox.isError && inbox.data !== undefined ? ` (${inbox.data})` : ""}
        </Button>}
        <Button className={reviewer ? "" : "ml-auto"} variant="secondary" disabled={query.isFetching}
          onClick={() => {
            void query.refetch();
            if (reviewer) void inbox.refetch();
          }}>Refresh</Button>
      </header>
      {navigation}
      <div className={styles.filters}>
        <label>Search requests
          <Search size={16} aria-hidden="true" />
          <Input type="search" maxLength={120} placeholder="Reference, employee or staff number"
            value={filters.search} onChange={(e) => change("search", e.target.value)} />
        </label>
        <label>Show
          <Select value={filters.scope} onChange={(e) => selectScope(e.target.value)}>
            <option value="all">All visible requests</option>
            {editor && <option value="mine">My requests</option>}
            {reviewer && <option value="assigned">Awaiting my review</option>}
          </Select>
        </label>
        <label>Change type
          <Select value={filters.kind} onChange={(e) => change("kind", e.target.value)}>
            <option value="">All changes</option>
            {Object.entries(changeKinds).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </Select>
        </label>
        <label>Status
          <Select disabled={filters.scope === "assigned"} value={filters.state} onChange={(e) => change("state", e.target.value)}>
            <option value="">All statuses</option>
            {Object.entries(states).map(([key, [label]]) => <option key={key} value={key}>{label}</option>)}
          </Select>
        </label>
        {filtered && <Button variant="ghost" onClick={() => { setFilters(initial); }}>Clear filters</Button>}
      </div>
      {query.isError ? <EmptyState title="Could not load employment changes" description={firstError(query.error)}
        action={<Button onClick={() => page > 1 ? setFilters({ ...filters, page: 1 }) : void query.refetch()}>
          {page > 1 ? "Return to first page" : "Try again"}</Button>} /> : (
        <div className={ui.table} aria-busy={query.isFetching || filters !== delayed}>
          <DataTable rows={result?.results} columns={headers} rowKey={(row) => row.reference}
            isLoading={query.isPending} emptyTitle={scope === "assigned" && !search && !kind ? "No requests awaiting your review" : filtered ? "No matching requests" : "No employment changes to show"}
            emptyDescription={scope === "assigned" && !search && !kind ? undefined : filtered ? "Try a different search or clear the filters." : undefined} />
        </div>
      )}
      {editor && !filtered && result?.count === 0 && (
        <p className={ui.note}>To start a draft, open a personnel file from{" "}
          <Link className="underline" href="/dashboard/people">Staff records</Link> and select Employment history.</p>
      )}
      {result && (result.next || result.previous) && (
        <footer className={styles.footer}>
          <Pagination page={page} count={result.count} hasNext={!!result.next} hasPrevious={!!result.previous}
            noun="requests" onPageChange={(next) => { setFilters({ ...filters, page: next }); }} />
        </footer>
      )}
    </section>
  );
}
