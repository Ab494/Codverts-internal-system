"use client";

import { useDeferredValue, useId, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, EyeOff } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { Pagination } from "@/components/ui/pagination";
import { Badge } from "@/components/ui/badge";
import { StatusBadge } from "@/components/ui/status-badge";
import { fetchManagedAccounts, fetchResetRequests, requestReset, type DeploymentAccess, type ManagedAccount, type RequestStatus, type ResetRequest } from "@/lib/account-management-api";
import { firstError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { StaffAccessDialog } from "./staff-access-dialog";

type Dialog =
  | { type: "request"; account: ManagedAccount; key: string; rotationOnly?: boolean }
  | { type: "review"; request: ResetRequest };

const statusLabels: Record<RequestStatus, string> = {
  authorized: "Authorized",
  awaiting_approval: "Pending (legacy)",
  approved: "Approved",
  rejected: "Rejected",
};

export const executionLabels: Record<string, string> = {
  direct_pending: "Verifying whether the password changed",
  password_changed: "Password changed",
  password_rejected: "The new password did not meet the connected system’s requirements",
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

const resetUnavailable: Record<ManagedAccount["readiness"], string> = {
  ready: "",
  protected: "This account is protected.",
  unavailable: "This account is inactive.",
  not_eligible: "This account is ineligible for an administrator reset.",
  stale: "Refresh the account from the connected system first.",
  not_configured: "Enable password resets in Integration settings first.",
};

export function DeploymentWorkspace({ deployment, operatorId }: { deployment: DeploymentAccess; operatorId: number }) {
  const [view, setView] = useState<"accounts" | "requests">("accounts");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<RequestStatus | "">("");
  const [accountPage, setAccountPage] = useState(1);
  const [requestPage, setRequestPage] = useState(1);
  const [dialog, setDialog] = useState<Dialog>();
  const [staffAccess, setStaffAccess] = useState<ManagedAccount>();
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
          {deployment.verification === "unverified" && <p className="text-sm text-muted">A platform administrator needs to connect this deployment before you can reset passwords.</p>}
          {deployment.verification === "unavailable" && <p className="text-sm text-muted">This deployment is unavailable.</p>}
          {accounts.isPending && <p role="status">Loading accounts…</p>}
          {accounts.isError && <p role="alert">Couldn’t load accounts. <Button size="sm" onClick={() => void accounts.refetch()}>Retry</Button></p>}
          {accounts.data && <>
            <div className="overflow-x-auto rounded-card border border-line" role="region" aria-label="Discovered accounts" tabIndex={0}>
              <table className="w-full min-w-[620px] text-left text-sm">
                <thead className="bg-gray-100 text-xs"><tr>{["Account", "Status", "Verified", "Action"].map((column) =>
                  <th key={column} scope="col" className="p-3">{column}</th>)}</tr></thead>
                <tbody className="divide-y divide-line">
                  {accounts.data.results.map((account) => {
                    const unavailable = deployment.can_request
                      ? resetUnavailable[account.readiness]
                      : "You don’t have reset permission for this deployment.";
                    return <tr key={account.id}>
                      <td className="p-3"><p className="font-semibold">{account.display_name}</p><p className="text-xs text-muted">ID {account.remote_id}</p></td>
                      <td className="p-3"><StatusBadge status={account.can_manage_access && !account.enabled ? "suspended" : account.readiness} /></td>
                      <td className="whitespace-nowrap p-3">{formatDateTime(account.verified_at)}</td>
                      <td className="p-3">
                        <Button size="sm" variant="secondary" disabled={!!unavailable}
                          aria-label={`Reset password for ${account.display_name}`}
                          onClick={() => setDialog({ type: "request", account, key: crypto.randomUUID() })}>Reset password</Button>
                        {account.can_manage_access && <Button size="sm" variant="secondary" className="ml-2"
                          onClick={() => setStaffAccess(account)}>
                          {account.pending_access_enabled != null ? "Check access change" : account.enabled ? "Suspend access" : "Restore access"}
                        </Button>}
                        {unavailable && <p className="mt-1 text-xs text-muted">{unavailable}</p>}
                      </td>
                    </tr>;
                  })}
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
                      <ResetStatus status={request.status} />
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
        deployment={deployment}
        onClose={() => setDialog(undefined)} onSaved={saved} />}
      {staffAccess && <StaffAccessDialog account={staffAccess} deployment={deployment.id}
        onClose={() => {
          setStaffAccess(undefined);
          void cache.invalidateQueries({ queryKey: ["account-management", "accounts", operatorId, deployment.id] });
        }}
        onComplete={(message) => {
          setStaffAccess(undefined);
          setNotice(message);
          void cache.invalidateQueries({ queryKey: ["account-management", "accounts", operatorId, deployment.id] });
        }} />}
    </div>
  );
}

function ResetStatus({ status }: { status: RequestStatus }) {
  return status === "awaiting_approval"
    ? <Badge solid tone="neutral">Pending (legacy)</Badge>
    : <StatusBadge status={status} className="whitespace-nowrap" />;
}

function PasswordField({ label, name, autoComplete, maxLength, disabled }: {
  label: string;
  name: string;
  autoComplete: "new-password" | "current-password";
  maxLength: number;
  disabled: boolean;
}) {
  const id = useId();
  const [visible, setVisible] = useState(false);
  const revealed = visible && !disabled;
  const Icon = revealed ? EyeOff : Eye;

  return (
    <div className="space-y-1 text-sm">
      <label htmlFor={id}>{label}</label>
      <div className="relative">
        <Input id={id} name={name} type={revealed ? "text" : "password"} autoComplete={autoComplete}
          required maxLength={maxLength} disabled={disabled} className="pr-11" />
        <button type="button" aria-controls={id} aria-label={`${revealed ? "Hide" : "Show"} ${label.toLowerCase()}`}
          disabled={disabled} onClick={() => setVisible(!visible)}
          className="absolute inset-y-0 right-0 grid w-10 place-items-center rounded-control text-muted hover:text-foreground focus-visible:outline-2 focus-visible:-outline-offset-2 disabled:opacity-50">
          <Icon className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}

export function ResetDialog({ dialog, deployment, onClose, onSaved }: {
  dialog: Dialog; deployment: Pick<DeploymentAccess, "name" | "environment_url">;
  onClose: () => void; onSaved: (message: string) => void;
}) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [reason, setReason] = useState("Routine password change");
  const [customReason, setCustomReason] = useState("");
  const effectiveReason = reason === "Other" ? customReason.trim() : reason;
  const [operationKey, setOperationKey] = useState(dialog.type === "request" ? dialog.key : "");
  const request = dialog.type === "review" ? dialog.request : undefined;
  const name = dialog.type === "request"
    ? (dialog.rotationOnly ? "codverts@gmail.com" : dialog.account.display_name)
    : dialog.request.account_name;

  function generatePassword(form: HTMLFormElement | null) {
    const password = form?.elements.namedItem("new-password");
    const confirmation = form?.elements.namedItem("confirm-password");

    if (!(password instanceof HTMLInputElement)
      || !(confirmation instanceof HTMLInputElement)) return;

    const bytes = crypto.getRandomValues(new Uint8Array(24));
    const generated = "Aa7!" + Array.from(bytes, byte =>
      byte.toString(16).padStart(2, "0")
    ).join("");

    password.value = generated;
    confirmation.value = generated;
    setError("");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending || dialog.type !== "request" || !effectiveReason) return;
    const form = event.currentTarget;
    const password = form.elements.namedItem("password");
    const newPassword = form.elements.namedItem("new-password");
    const confirmPassword = form.elements.namedItem("confirm-password");
    if (!(password instanceof HTMLInputElement) || !(newPassword instanceof HTMLInputElement)
      || !(confirmPassword instanceof HTMLInputElement)) return;
    if (newPassword.value !== confirmPassword.value) {
      setError("The new passwords must match.");
      return;
    }
    const value = password.value;
    const replacement = newPassword.value;
    password.value = "";
    newPassword.value = "";
    confirmPassword.value = "";
    setPending(true);
    setError("");
    try {
      const reset = await requestReset(dialog.account.id, effectiveReason, operationKey, value, replacement, dialog.rotationOnly);
      if (reset.remote_status === "password_rejected") {
        setError(executionLabels.password_rejected);
        setOperationKey(crypto.randomUUID());
        return;
      }
      onSaved(executionLabels[reset.remote_status] || "Reset authorized. Waiting for dispatch.");
    } catch (failure) {
      setError(firstError(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <Modal title={dialog.type === "request" ? "Change password" : "Password change details"}
      onClose={() => { if (!pending) onClose(); }}>
      <div className="space-y-4">
        <div className="rounded-control border border-line p-3 text-sm">
          <p className="font-semibold">{name}</p><p className="break-all text-muted">{deployment.name} · {deployment.environment_url}</p>
        </div>
        {request && <>
          <div><ResetStatus status={request.status} /><p className="mt-2 break-words whitespace-pre-wrap text-sm">{request.reason}</p></div>
          {(request.status === "authorized" || request.status === "approved") && <p className="text-sm text-muted">
            {executionLabels[request.remote_status] || "Waiting for dispatch."}
          </p>}
          <div><h3 className="font-semibold">History</h3><ul className="mt-1 divide-y divide-line">
            {request.events.map((event) => <li key={event.id} className="py-2 text-sm">
              <span className="capitalize">{event.action.replaceAll("_", " ")}</span> by {event.actor_name || (event.actor ? `operator #${event.actor}` : "System")}
              <span className="block text-xs text-muted">{formatDateTime(event.created_at)}</span>
            </li>)}
          </ul></div>
        </>}
        {dialog.type === "request" && <form className="space-y-3" onSubmit={submit}>
          <div className="space-y-2">
            <PasswordField label="New password" name="new-password" autoComplete="new-password" maxLength={256} disabled={pending} />
            <Button size="sm" variant="secondary" disabled={pending}
              onClick={(event) => generatePassword(event.currentTarget.form)}>
              Generate strong password
            </Button>
          </div>
          <PasswordField label="Confirm new password" name="confirm-password" autoComplete="new-password" maxLength={256} disabled={pending} />
          <label className="block space-y-1 text-sm">
            <span>Reason for password change</span>
            <Select value={reason} disabled={pending}
              onChange={(event) => setReason(event.target.value)}>
              <option>Routine password change</option>
              <option>Employee offboarding</option>
              <option>Security precaution</option>
              <option>Credential compromise</option>
              <option>Other</option>
            </Select>
          </label>
          {reason === "Other" && <label className="block space-y-1 text-sm">
            <span>Specify reason</span>
            <Textarea required maxLength={500} value={customReason}
              disabled={pending}
              onChange={(event) => setCustomReason(event.target.value)} />
          </label>}
          <PasswordField label="Your Codverts Ops password" name="password" autoComplete="current-password" maxLength={1024} disabled={pending} />
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
          <div className="flex flex-wrap justify-end gap-2 border-t border-line pt-4">
            <Button variant="secondary" disabled={pending} onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={pending || !effectiveReason}>
              {pending ? "Changing password…" : "Change password"}
            </Button>
          </div>
        </form>}
      </div>
    </Modal>
  );
}
