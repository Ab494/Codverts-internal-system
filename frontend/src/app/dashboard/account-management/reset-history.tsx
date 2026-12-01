"use client";

import { useDeferredValue, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/field";
import { Pagination } from "@/components/ui/pagination";
import { fetchResetHistory, type ResetRequest } from "@/lib/account-management-api";
import { formatDateTime } from "@/lib/format";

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

export function ResetHistory({ operatorId }: { operatorId: number }) {
  const [search, setSearch] = useState("");
  const [outcome, setOutcome] = useState("");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<ResetRequest>();
  const query = useDeferredValue(search.trim());
  const history = useQuery({
    queryKey: ["account-management", "reset-history", operatorId, page, query, outcome],
    queryFn: ({ signal }) => fetchResetHistory(page, query, outcome, signal),
    refetchInterval: 15000,
  });
  const current = open && (history.data?.results.find((request) => request.id === open.id) ?? open);

  return (
    <Card className="min-w-0 space-y-4 p-4">
      <div className="flex flex-wrap gap-3">
        <Input type="search" aria-label="Search reset history" placeholder="Search systems or accounts…" maxLength={150}
          className="max-w-xs" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
        <Select aria-label="Filter history by outcome" className="max-w-xs" value={outcome}
          onChange={(event) => { setOutcome(event.target.value); setPage(1); }}>
          <option value="">All outcomes</option>
          {Object.entries(outcomes).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </Select>
      </div>
      {history.isPending && <p role="status">Loading reset history…</p>}
      {history.isError && <p role="alert">Couldn’t load reset history. <Button size="sm" onClick={() => void history.refetch()}>Retry</Button></p>}
      {history.data && <>
        <div className="overflow-x-auto rounded-card border border-line" role="region" aria-label="Reset history" tabIndex={0}>
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="bg-gray-100 text-xs"><tr>
              {["System", "Account", "Operator", "Started", "Outcome", "Action"].map((label) => <th key={label} scope="col" className="p-3">{label}</th>)}
            </tr></thead>
            <tbody className="divide-y divide-line">
              {history.data.results.map((request) => <tr key={request.id}>
                <td className="p-3"><p className="font-semibold">{request.deployment_name}</p><p className="max-w-52 break-all text-xs text-muted">{request.environment_url}</p></td>
                <td className="p-3">{request.account_name}</td>
                <td className="p-3">{request.requester_name || `Operator #${request.requester}`}</td>
                <td className="whitespace-nowrap p-3">{formatDateTime(request.created_at)}</td>
                <td className="p-3">{executionLabels[request.remote_status] ?? requestLabels[request.status]}</td>
                <td className="p-3"><Button size="sm" variant="secondary" onClick={() => setOpen(request)}>View details</Button></td>
              </tr>)}
              {!history.data.results.length && <tr><td colSpan={6} className="p-4 text-center text-muted">No matching resets.</td></tr>}
            </tbody>
          </table>
        </div>
        <Pagination page={page} count={history.data.count} hasPrevious={!!history.data.previous}
          hasNext={!!history.data.next} noun="resets" onPageChange={setPage} />
      </>}
      {current && <ResetDialog dialog={{ type: "review", request: current }}
        deployment={{ name: current.deployment_name, environment_url: current.environment_url }}
        onClose={() => setOpen(undefined)} onSaved={() => setOpen(undefined)} />}
    </Card>
  );
}
