"use client";

import { useDeferredValue, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { Pagination } from "@/components/ui/pagination";
import { StatusBadge } from "@/components/ui/status-badge";
import { decideReset, fetchManagedAccounts, fetchResetRequests, requestReset, type DeploymentAccess, type ManagedAccount, type RequestStatus, type ResetRequest } from "@/lib/account-management-api";
import { firstError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

type Dialog =
  | { type: "request"; account: ManagedAccount; key: string }
  | { type: "review"; request: ResetRequest };

const statusLabels: Record<RequestStatus, string> = {
  awaiting_approval: "Awaiting approval",
  approved: "Approved",
  rejected: "Rejected",
};

const executionLabels: Record<string, string> = {
  scheduled: "Queued for dispatch",
  blocked: "Reset blocked because access or account eligibility changed",
  queued: "Queued by the deployment",
  processing: "Deployment is processing the reset",
  receipt_pending: "Waiting to verify the deployment’s response",
  link_sent: "Reset email accepted by the deployment’s mail service",
  target_ineligible: "Deployment blocked the reset for this account",
  expired: "Reset operation expired",
  needs_review: "Delivery uncertain. Review before sending another reset.",
};

export function DeploymentWorkspace({ deployment, operatorId }: { deployment: DeploymentAccess; operatorId: number }) {
  const [view, setView] = useState<"accounts" | "requests">("accounts");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<RequestStatus | "">("");
  const [accountPage, setAccountPage] = useState(1);
  const [requestPage, setRequestPage] = useState(1);
  const [dialog, setDialog] = useState<Dialog>();
  const [notice, setNotice] = useState("");
  const cache = useQueryClient();
  const query = useDeferredValue(search.trim());
  const accounts = useQuery({
    queryKey: ["account-management", "accounts", operatorId, deployment.id, accountPage, query],
    queryFn: ({ signal }) => fetchManagedAccounts(deployment.id, accountPage, query, signal),
    enabled: view === "accounts",
  });
  const requests = useQuery({
    queryKey: ["account-management", "requests", operatorId, deployment.id, requestPage, status],
    queryFn: ({ signal }) => fetchResetRequests(deployment.id, requestPage, status, signal),
    enabled: view === "requests",
    refetchInterval: 15000,
  });
  const openRequest = dialog?.type === "review" ? dialog.request : undefined;
  const currentRequest = openRequest && (
    requests.data?.results.find((request) => request.id === openRequest.id) ?? openRequest
  );

  function saved(message: string) {
    setDialog(undefined);
    setNotice(message);
    setView("requests");
    setStatus("");
    setRequestPage(1);
    void cache.invalidateQueries({ queryKey: ["account-management", "requests", operatorId, deployment.id] });
  }

  return (
    <div className="min-w-0 space-y-4">
      <Card className="flex flex-wrap items-center justify-between gap-3 p-4">
        <div className="min-w-0">
          <h2 className="font-semibold">{deployment.name}</h2>
          <p className="break-all text-sm text-muted">{deployment.environment_url || "Unconfigured environment"}</p>
        </div>
        <div className="text-sm"><StatusBadge status={deployment.verification} />
          {deployment.last_verified_at && <p className="mt-1 text-xs text-muted">Last verified {formatDateTime(deployment.last_verified_at)}</p>}
        </div>
      </Card>
      {notice && <p role="status" className="text-sm text-green-800">{notice}</p>}
      <nav aria-label="Account Management views" className="flex gap-2 border-b border-line pb-2">
        <Button size="sm" variant={view === "accounts" ? "primary" : "secondary"} aria-current={view === "accounts" ? "page" : undefined}
          onClick={() => setView("accounts")}>Accounts</Button>
        <Button size="sm" variant={view === "requests" ? "primary" : "secondary"} aria-current={view === "requests" ? "page" : undefined}
          onClick={() => setView("requests")}>Reset requests</Button>
      </nav>
      {view === "accounts" ? (
        <Card className="min-w-0 space-y-3 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-semibold">Discovered accounts</h3>
            <Input type="search" aria-label="Search accounts" placeholder="Search accounts…" maxLength={150} className="max-w-xs"
              value={search} onChange={(event) => { setSearch(event.target.value); setAccountPage(1); }} />
          </div>
          {deployment.verification !== "verified" && <p className="text-sm text-muted">Reset requests require a verified account snapshot from the past hour.</p>}
          {accounts.isPending && <p role="status">Loading accounts…</p>}
          {accounts.isError && <p role="alert">Couldn’t load accounts. <Button size="sm" onClick={() => void accounts.refetch()}>Retry</Button></p>}
          {accounts.data && <>
            <div className="overflow-x-auto rounded-card border border-line" role="region" aria-label="Discovered accounts" tabIndex={0}>
              <table className="w-full min-w-[620px] text-left text-sm">
                <thead className="bg-gray-100 text-xs"><tr>{["Account", "Status", "Verified", "Action"].map((column) =>
                  <th key={column} scope="col" className="p-3">{column}</th>)}</tr></thead>
                <tbody className="divide-y divide-line">
                  {accounts.data.results.map((account) => <tr key={account.id}>
                    <td className="p-3"><p className="font-semibold">{account.display_name}</p><p className="text-xs text-muted">ID {account.remote_id}</p></td>
                    <td className="p-3"><StatusBadge status={account.readiness} /></td>
                    <td className="whitespace-nowrap p-3">{formatDateTime(account.verified_at)}</td>
                    <td className="whitespace-nowrap p-3">
                      {deployment.can_request && account.readiness === "ready" ? <Button size="sm" variant="secondary"
                        aria-label={`Request reset for ${account.display_name}`}
                        onClick={() => setDialog({ type: "request", account, key: crypto.randomUUID() })}>Request reset</Button> : <span className="text-muted">–</span>}
                    </td>
                  </tr>)}
                  {!accounts.data.results.length && <tr><td colSpan={4} className="p-4 text-center text-muted">{query ? "No accounts match your search." : "No verified accounts are available for this deployment."}</td></tr>}
                </tbody>
              </table>
            </div>
            <Pagination page={accountPage} count={accounts.data.count} hasPrevious={!!accounts.data.previous}
              hasNext={!!accounts.data.next} noun="accounts" onPageChange={setAccountPage} />
          </>}
        </Card>
      ) : (
        <Card className="min-w-0 space-y-3 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-semibold">Reset requests</h3>
            <Select aria-label="Filter requests by status" className="max-w-xs" value={status}
              onChange={(event) => { setStatus(event.target.value as RequestStatus | ""); setRequestPage(1); }}>
              <option value="">All statuses</option>
              {Object.entries(statusLabels).map(([value, label]) => <option value={value} key={value}>{label}</option>)}
            </Select>
          </div>
          {requests.isPending && <p role="status">Loading requests…</p>}
          {requests.isError && <p role="alert">Couldn’t load requests. <Button size="sm" onClick={() => void requests.refetch()}>Retry</Button></p>}
          {requests.data && <>
            <div className="overflow-x-auto rounded-card border border-line" role="region" aria-label="Reset requests" tabIndex={0}>
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead className="bg-gray-100 text-xs"><tr>{["Account", "Requested by", "Requested on", "Status", "Action"].map((column) =>
                  <th key={column} scope="col" className="p-3">{column}</th>)}</tr></thead>
                <tbody className="divide-y divide-line">
                  {requests.data.results.map((request) => <tr key={request.id}>
                    <td className="p-3 font-semibold">{request.account_name}</td>
                    <td className="p-3">{request.requester_name || `Operator #${request.requester}`}</td>
                    <td className="whitespace-nowrap p-3">{formatDateTime(request.created_at)}</td>
                    <td className="p-3">
                      <StatusBadge status={request.status} className="whitespace-nowrap" />
                      {executionLabels[request.remote_status] && <p className="mt-1 text-xs text-muted">{executionLabels[request.remote_status]}</p>}
                    </td>
                    <td className="p-3"><Button size="sm" variant="secondary" onClick={() => setDialog({ type: "review", request })}>View request</Button></td>
                  </tr>)}
                  {!requests.data.results.length && <tr><td colSpan={5} className="p-4 text-center text-muted">No reset requests to show.</td></tr>}
                </tbody>
              </table>
            </div>
            <Pagination page={requestPage} count={requests.data.count} hasPrevious={!!requests.data.previous}
              hasNext={!!requests.data.next} noun="requests" onPageChange={setRequestPage} />
          </>}
        </Card>
      )}
      {dialog && <ResetDialog dialog={currentRequest ? { type: "review", request: currentRequest } : dialog}
        deployment={deployment} operatorId={operatorId}
        onClose={() => setDialog(undefined)} onSaved={saved} />}
    </div>
  );
}

function ResetDialog({ dialog, deployment, operatorId, onClose, onSaved }: {
  dialog: Dialog; deployment: DeploymentAccess; operatorId: number;
  onClose: () => void; onSaved: (message: string) => void;
}) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [reason, setReason] = useState("");
  const request = dialog.type === "review" ? dialog.request : undefined;
  const canDecide = !!request && request.status === "awaiting_approval" && deployment.can_approve && request.requester !== operatorId;
  const name = dialog.type === "request" ? dialog.account.display_name : dialog.request.account_name;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const form = event.currentTarget;
    const password = form.elements.namedItem("password");
    if (!(password instanceof HTMLInputElement)) return;
    const value = password.value;
    password.value = "";
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    const decision = submitter instanceof HTMLButtonElement && submitter.value === "rejected" ? "rejected" : "approved";
    setPending(true);
    setError("");
    try {
      if (dialog.type === "request") {
        await requestReset(dialog.account.id, reason.trim(), dialog.key, value);
        onSaved("Request submitted for independent approval.");
      } else if (canDecide) {
        await decideReset(dialog.request.id, decision, value);
        onSaved(decision === "approved" ? "Approval recorded." : "Request rejected.");
      }
    } catch (failure) {
      setError(firstError(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <Modal title={dialog.type === "request" ? "Request administrator reset" : "Administrator reset request"}
      onClose={() => { if (!pending) onClose(); }}>
      <div className="space-y-4">
        <div className="rounded-control border border-line p-3 text-sm">
          <p className="font-semibold">{name}</p><p className="break-all text-muted">{deployment.name} · {deployment.environment_url}</p>
        </div>
        {dialog.type === "request" && <p className="text-sm text-muted">Another authorized operator must approve this request.</p>}
        {request && <>
          <div><StatusBadge status={request.status} /><p className="mt-2 break-words whitespace-pre-wrap text-sm">{request.reason}</p></div>
          {request.status === "approved" && <p className="text-sm text-muted">
            {executionLabels[request.remote_status] || "Approval recorded. Waiting for staging dispatch."}
          </p>}
          <div><h3 className="font-semibold">History</h3><ul className="mt-1 divide-y divide-line">
            {request.events.map((event) => <li key={event.id} className="py-2 text-sm">
              <span className="capitalize">{event.action.replaceAll("_", " ")}</span> by {event.actor_name || (event.actor ? `operator #${event.actor}` : "System")}
              <span className="block text-xs text-muted">{formatDateTime(event.created_at)}</span>
            </li>)}
          </ul></div>
        </>}
        {(dialog.type === "request" || canDecide) && <form className="space-y-3" onSubmit={submit}>
          {dialog.type === "request" && <label className="block text-sm">Reason
            <Textarea required maxLength={500} value={reason} disabled={pending} onChange={(event) => setReason(event.target.value)} />
          </label>}
          <label className="block text-sm">Your Codverts Ops password
            <Input name="password" type="password" autoComplete="current-password" required maxLength={1024} disabled={pending} />
          </label>
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
          <div className="flex flex-wrap gap-2">
            {dialog.type === "request" ? <Button type="submit" disabled={pending || !reason.trim()}>{pending ? "Submitting…" : "Submit request"}</Button> : <>
              <Button type="submit" value="approved" disabled={pending}>Approve</Button>
              <Button type="submit" value="rejected" variant="secondary" disabled={pending}>Reject</Button>
            </>}
          </div>
        </form>}
      </div>
    </Modal>
  );
}
