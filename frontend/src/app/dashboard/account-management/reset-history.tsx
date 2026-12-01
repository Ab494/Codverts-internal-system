"use client";

import { useDeferredValue, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { Pagination } from "@/components/ui/pagination";
import { fetchResetHistory, fetchStaffAccessHistory, type ResetRequest, type StaffAccessHistoryEntry } from "@/lib/account-management-api";
import { formatDateTime } from "@/lib/format";
import type { PaginatedResponse } from "@/lib/types";

import { executionLabels, ResetDialog } from "./workspace";

const outcomes = {
  password_changed: "Password changed",
  direct_pending: "Verifying result",
  needs_review: "Needs review",
  password_rejected: "Password rejected",
  blocked: "Blocked",
  target_ineligible: "Account ineligible",
  expired: "Expired",
  link_sent: "Reset email accepted",
};

const requestLabels = {
  authorized: "Waiting for dispatch",
  awaiting_approval: "Pending (legacy)",
  approved: "Waiting for dispatch",
  rejected: "Rejected",
};

const staffOutcomes: Record<string, string> = {
  pending: "Verifying result",
  access_suspended: "Access suspended",
  access_restored: "Access restored",
  suspend_ineligible: "Suspension declined",
  restore_ineligible: "Restoration declined",
  access_rejected: "Access change rejected",
};

type HistoryRecord = ResetRequest | StaffAccessHistoryEntry;

export function ResetHistory({ operatorId, canManageConnectors }: { operatorId: number; canManageConnectors: boolean }) {
  const [view, setView] = useState<"passwords" | "staff">("passwords");
  const [search, setSearch] = useState("");
  const [outcome, setOutcome] = useState("");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<HistoryRecord>();
  const staff = view === "staff" && canManageConnectors;
  const query = useDeferredValue(search.trim());
  const history = useQuery<PaginatedResponse<HistoryRecord>>({
    queryKey: ["account-management", "reset-history", operatorId, page, query, outcome, staff],
    queryFn: ({ signal }) => (staff ? fetchStaffAccessHistory : fetchResetHistory)(page, query, outcome, signal),
    refetchInterval: 15000,
  });
  const current = open && (history.data?.results.find((request) => request.id === open.id) ?? open);

  function selectView(next: "passwords" | "staff") {
    setView(next);
    setOutcome("");
    setPage(1);
    setOpen(undefined);
  }

  return (
    <Card className="min-w-0 space-y-4 p-4">
      {canManageConnectors && <nav aria-label="Account history categories" className="flex flex-wrap gap-2">
        <Button size="sm" variant={!staff ? "primary" : "secondary"} aria-current={!staff ? "page" : undefined}
          onClick={() => selectView("passwords")}>Password resets</Button>
        <Button size="sm" variant={staff ? "primary" : "secondary"} aria-current={staff ? "page" : undefined}
          onClick={() => selectView("staff")}>Staff access</Button>
      </nav>}
      <div className="flex flex-wrap gap-3">
        <Input type="search" aria-label="Search account history" placeholder="Search systems or accounts…" maxLength={150}
          className="max-w-xs" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
        <Select aria-label="Filter history by outcome" className="max-w-xs" value={outcome}
          onChange={(event) => { setOutcome(event.target.value); setPage(1); }}>
          <option value="">All outcomes</option>
          {Object.entries(staff ? staffOutcomes : outcomes).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </Select>
      </div>
      {history.isPending && <p role="status">Loading account history…</p>}
      {history.isError && <p role="alert">Couldn’t load account history. <Button size="sm" onClick={() => void history.refetch()}>Retry</Button></p>}
      {history.data && <>
        <div className="overflow-x-auto rounded-card border border-line" role="region" aria-label={staff ? "Staff access history" : "Reset history"} tabIndex={0}>
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="bg-gray-100 text-xs"><tr>
              {["System", "Account", "Operator", "Started", ...(staff ? ["Change"] : []), "Outcome", "Action"]
                .map((label) => <th key={label} scope="col" className="p-3">{label}</th>)}
            </tr></thead>
            <tbody className="divide-y divide-line">
              {history.data.results.map((request) => <tr key={request.id}>
                <td className="p-3"><p className="font-semibold">{request.deployment_name}</p><p className="max-w-52 break-all text-xs text-muted">{request.environment_url}</p></td>
                <td className="p-3">{request.account_name}</td>
                <td className="p-3">{request.requester_name || `Operator #${request.requester}`}</td>
                <td className="whitespace-nowrap p-3">{formatDateTime(request.created_at)}</td>
                {staff && "enabled" in request && <td className="p-3">{request.enabled ? "Restore access" : "Suspend access"}</td>}
                <td className="p-3">{"outcome" in request
                  ? staffOutcomes[request.outcome] ?? request.outcome
                  : executionLabels[request.remote_status] ?? requestLabels[request.status]}</td>
                <td className="p-3"><Button size="sm" variant="secondary" onClick={() => setOpen(request)}>View details</Button></td>
              </tr>)}
              {!history.data.results.length && <tr><td colSpan={staff ? 7 : 6} className="p-4 text-center text-muted">No matching operations.</td></tr>}
            </tbody>
          </table>
        </div>
        <Pagination page={page} count={history.data.count} hasPrevious={!!history.data.previous}
          hasNext={!!history.data.next} noun={staff ? "access changes" : "resets"} onPageChange={setPage} />
      </>}
      {current && !("outcome" in current) && <ResetDialog dialog={{ type: "review", request: current }}
        deployment={{ name: current.deployment_name, environment_url: current.environment_url }}
        onClose={() => setOpen(undefined)} onSaved={() => setOpen(undefined)} />}
      {current && "outcome" in current && canManageConnectors && <Modal title="Staff access details" onClose={() => setOpen(undefined)}>
        <div className="space-y-3 text-sm">
          <div>
            <p className="font-semibold">{current.account_name}</p>
            <p className="break-all text-muted">{current.deployment_name} · {current.environment_url}</p>
          </div>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2">
            <dt className="font-medium">Action</dt><dd>{current.enabled ? "Restore access" : "Suspend access"}</dd>
            <dt className="font-medium">Operator</dt><dd>{current.requester_name || `Operator #${current.requester}`}</dd>
            <dt className="font-medium">Started</dt><dd>{formatDateTime(current.created_at)}</dd>
            <dt className="font-medium">Completed</dt><dd>{formatDateTime(current.completed_at)}</dd>
            <dt className="font-medium">Outcome</dt><dd>{staffOutcomes[current.outcome] ?? current.outcome}</dd>
            <dt className="font-medium">Reason</dt><dd className="break-words whitespace-pre-wrap">{current.reason}</dd>
          </dl>
        </div>
      </Modal>}
    </Card>
  );
}
