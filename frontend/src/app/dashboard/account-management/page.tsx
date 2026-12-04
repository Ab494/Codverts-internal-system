"use client";

import { Suspense, useDeferredValue, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Settings } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { PageHeader } from "@/components/ui/page-header";
import { Pagination } from "@/components/ui/pagination";
import { StatusBadge } from "@/components/ui/status-badge";
import { fetchManagedDeployments, fetchOperatorAccess, fetchVerificationOverview, operatorAccessKey, saveBulkRotationRequest, type DeploymentAccess } from "@/lib/account-management-api";
import { deploymentEnvironments } from "@/lib/systems-api";
import { fetchMe } from "@/lib/auth";
import { firstError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

import { DeploymentWorkspace, ResetDialog } from "./workspace";
import { BulkRotations } from "./bulk-rotations";
import { EnrollmentDialog } from "./enrollment-dialog";
import { ResetHistory } from "./reset-history";

const readinessLabels: Record<NonNullable<DeploymentAccess["shared_admin"]>["status"], string> = {
  ready: "Ready",
  unverified: "Needs verification",
  stale: "Needs verification",
  unavailable: "Deployment or account inactive",
  protected: "Protected account",
  not_eligible: "Account ineligible",
  not_configured: "Password resets disabled",
  permission_required: "Reset permission required",
};

function readiness(deployment: DeploymentAccess) {
  const status = deployment.shared_admin?.status ?? "unverified";
  return status === "unverified" && !deployment.last_verified_at ? "Not connected" : readinessLabels[status];
}

async function fetchSharedDeployments(search: string, signal: AbortSignal) {
  const rows = new Map<number, DeploymentAccess>();
  for (let page = 1; ; page++) {
    const result = await fetchManagedDeployments(page, search, signal, true);
    for (const row of result.results) rows.set(row.id, row);
    if (!result.next) return [...rows.values()];
  }
}

const pageSize = 20;

export default function AccountManagementPage() {
  return <Suspense fallback={<p className="p-4" role="status">Loading Account Management…</p>}>
    <AccountManagementRoute />
  </Suspense>;
}

function AccountManagementRoute() {
  const params = useSearchParams();
  return <AccountManagementWorkspace key={params.toString()} params={params} />;
}

function AccountManagementWorkspace({ params }: { params: Pick<URLSearchParams, "get"> }) {
  const { data: me, isError: sessionError } = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const access = useQuery({
    queryKey: operatorAccessKey(me?.id),
    queryFn: ({ signal }) => fetchOperatorAccess(signal),
    enabled: !!me,
  });
  const [search, setSearch] = useState("");
  const [environmentFilter, setEnvironmentFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("");
  const [selection, setSelection] = useState<Set<number>>(() => new Set());
  const [bulkResults, setBulkResults] = useState<{ id?: string }>();
  const [reviewKey, setReviewKey] = useState<string>();
  const [savingReview, setSavingReview] = useState(false);
  const [reviewError, setReviewError] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<DeploymentAccess>();
  const [rotation, setRotation] = useState<{ deployment: DeploymentAccess; key: string }>();
  const [connecting, setConnecting] = useState<DeploymentAccess>();
  const [attentionOverride, setNeedsAttention] = useState<boolean>();
  const [settingsOverride, setSettingsOpen] = useState<boolean>();
  const needsAttention = attentionOverride ?? params.get("attention") === "1";
  const settingsOpen = settingsOverride ?? params.get("view") === "integration";
  const [view, setView] = useState<"shared" | "all" | "history">("shared");
  const [notice, setNotice] = useState("");
  const cache = useQueryClient();
  const query = useDeferredValue(search.trim());
  const inSettings = settingsOpen && !!access.data?.can_manage_connectors;
  const sharedView = !inSettings && view === "shared";
  const showHistory = !inSettings && view === "history";
  const deployments = useQuery({
    queryKey: ["account-management", "deployments", me?.id, page, query, sharedView, inSettings && needsAttention],
    queryFn: ({ signal }) => fetchManagedDeployments(page, query, signal, sharedView, inSettings && needsAttention),
    enabled: !!access.data?.has_access && !selected && !showHistory && !sharedView,
  });

  const shared = useQuery({
    queryKey: ["account-management", "deployments", me?.id, "shared", query],
    queryFn: ({ signal }) => fetchSharedDeployments(query, signal),
    enabled: !!access.data?.has_access && !selected && sharedView,
    refetchInterval: 60000,
  });
  const matching = (shared.data ?? []).filter((row) =>
    (!statusFilter || readiness(row) === statusFilter)
    && (environmentFilter === "all" || row.environment === environmentFilter));
  const sharedPage = Math.min(page, Math.max(1, Math.ceil(matching.length / pageSize)));
  const current = sharedView ? shared : deployments;
  const rows = sharedView ? matching.slice((sharedPage - 1) * pageSize, sharedPage * pageSize) : deployments.data?.results ?? [];
  const eligible = matching.filter((row) => row.shared_admin?.status === "ready");
  const selectedRows = matching.filter((row) => selection.has(row.id));
  const unavailable = matching.filter((row) => row.shared_admin?.status !== "ready");
  const allSelected = eligible.length > 0 && eligible.every((row) => selection.has(row.id));

  const overview = useQuery({
    queryKey: ["account-management", "overview", me?.id],
    queryFn: ({ signal }) => fetchVerificationOverview(signal),
    enabled: !!access.data?.has_access && !selected && !sharedView && !showHistory,
  });

  function showSettings(open: boolean) {
    setSettingsOpen(open);
    setNeedsAttention(false);
    setSearch("");
    setSelection(new Set());
    setPage(1);
    setNotice("");
  }

  return (
    <div className="min-w-0 space-y-4 px-4 py-4 sm:px-6">
      <PageHeader title={inSettings ? "Integration settings" : "Account Management"}
        description={inSettings ? "Connect deployments and verify connector access." : "Find administrator accounts and change their passwords."}
        actions={!selected && access.data?.can_manage_connectors && (
          inSettings ? (
            <Button size="sm" variant="ghost" onClick={() => showSettings(false)}>
              <ArrowLeft size={16} /> Back to Account Management
            </Button>
          ) : (
            <Button size="sm" variant="secondary" onClick={() => showSettings(true)}>
              <Settings size={16} /> Integration settings
            </Button>
          )
        )} />
      {notice && <p role="status" className="text-sm text-green-700">{notice}</p>}
      {sessionError && <p role="alert">Couldn’t load your session. Sign in again to continue.</p>}
      {!sessionError && access.isPending && <p role="status">Checking deployment access…</p>}
      {access.isError && <p role="alert">Couldn’t check access. <Button size="sm" onClick={() => void access.refetch()}>Retry</Button></p>}
      {access.data && !access.data.has_access && <Card>You don’t have an Account Management deployment grant.</Card>}
      {access.data?.has_access && (selected && me ? (
        <>
          <Button size="sm" variant="ghost" onClick={() => setSelected(undefined)}><ArrowLeft size={16} /> Back to deployments</Button>
          <DeploymentWorkspace key={selected.id} deployment={selected} operatorId={me.id} />
        </>
      ) : (
        <>
          {!inSettings && <nav aria-label="Account Management views" className="flex flex-wrap gap-2">
            <Button size="sm" variant={sharedView ? "primary" : "secondary"} aria-current={sharedView ? "page" : undefined}
              onClick={() => { setView("shared"); setPage(1); }}>Shared super-admin</Button>
            <Button size="sm" variant={view === "all" ? "primary" : "secondary"} aria-current={view === "all" ? "page" : undefined}
              onClick={() => { setView("all"); setPage(1); }}>All deployments</Button>
            <Button size="sm" variant={showHistory ? "primary" : "secondary"} aria-current={showHistory ? "page" : undefined}
              onClick={() => { setView("history"); setNotice(""); }}>History</Button>
          </nav>}
          {showHistory && me ? <>
            <div className="flex justify-end">
              <Button size="sm" variant="secondary" onClick={() => setBulkResults({})}>Bulk rotations</Button>
            </div>
            <ResetHistory operatorId={me.id} canManageConnectors={!!access.data?.can_manage_connectors} />
          </> : <>
          {!sharedView && overview.data && <div className="grid gap-2 sm:grid-cols-3">
            {([["Deployments", overview.data.total], ["Recently verified", overview.data.verified],
              ["Require verification", overview.data.needs_verification]] as const).map(([label, count]) => (
              <Card key={label} className="p-3"><p className="text-sm text-muted">{label}</p><p className="text-xl font-bold">{count}</p></Card>
            ))}
          </div>}
        <Card className="min-w-0 space-y-3 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-semibold">{sharedView ? "codverts@gmail.com" : "Deployments"}</h2>
            <Input type="search" aria-label="Search deployments" placeholder="Search deployments…" maxLength={150}
              className="max-w-xs" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); setSelection(new Set()); }} />
          </div>
          {inSettings && <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={needsAttention} onChange={(event) => {
              setNeedsAttention(event.target.checked); setPage(1);
            }} />
            Needs attention only
          </label>}
          {sharedView && <div className="flex flex-wrap items-center gap-2">
            <Select className="max-w-xs" aria-label="Environment" value={environmentFilter} onChange={(event) => {
              setEnvironmentFilter(event.target.value); setPage(1); setSelection(new Set());
            }}>
              <option value="all">All environments</option>
              {Object.entries(deploymentEnvironments).map(([value, label]) =>
                <option key={value} value={value}>{label}</option>)}
            </Select>
            <Select className="max-w-xs" aria-label="Reset readiness" value={statusFilter} onChange={(event) => {
              setStatusFilter(event.target.value); setPage(1); setSelection(new Set());
            }}>
              <option value="">All readiness statuses</option>
              {[...new Set(["Not connected", ...Object.values(readinessLabels)])].map((label) =>
                <option key={label} value={label}>{label}</option>)}
            </Select>
            <Button size="sm" variant="secondary" disabled={!eligible.length} onClick={() =>
              setSelection(allSelected ? new Set() : new Set(eligible.map((row) => row.id)))
            }>{allSelected ? "Clear selection" : `Select all eligible (${eligible.length})`}</Button>
            <Button size="sm" disabled={!selectedRows.length} onClick={() => { setReviewError(""); setReviewKey(crypto.randomUUID()); void shared.refetch(); }}>
              Review selection
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setBulkResults({})}>Bulk rotation results</Button>
            <span aria-live="polite" className="text-sm text-muted">{selectedRows.length} selected</span>
          </div>}
          {current.isPending && <p role="status">Loading deployments…</p>}
          {current.isError && <p role="alert">Couldn’t load deployments. <Button size="sm" onClick={() => void current.refetch()}>Retry</Button></p>}
          {current.data && (
            <>
              <div className="overflow-x-auto rounded-card border border-line" role="region" aria-label="Deployments" tabIndex={0}>
                <table className="w-full min-w-[700px] text-left text-sm">
                  <thead className="bg-gray-100 text-xs"><tr>
                    {sharedView && <th scope="col" className="p-3">Select</th>}
                    {["System / client", "Environment", sharedView ? "Reset readiness" : "Discovery",
                      sharedView ? "Last password change" : "Last verified", "Action"].map((column) => <th key={column} scope="col" className="p-3">{column}</th>)}
                  </tr></thead>
                  <tbody className="divide-y divide-line">
                    {rows.map((deployment) => <tr key={deployment.id}>
                      {sharedView && <td className="p-3"><input type="checkbox"
                        aria-label={`Select ${deployment.name}, ${deployment.environment_url}`}
                        checked={selection.has(deployment.id)}
                        disabled={deployment.shared_admin?.status !== "ready" && !selection.has(deployment.id)}
                        onChange={(event) => {
                          const checked = event.target.checked;
                          setSelection((previous) => {
                            const next = new Set(previous);
                            if (checked) next.add(deployment.id);
                            else next.delete(deployment.id);
                            return next;
                          });
                        }} /></td>}
                      <td className="p-3"><p className="font-semibold">{deployment.name}</p><p className="text-xs text-muted">{deployment.client}</p></td>
                      <td className="max-w-52 p-3">
                        <Badge>{deploymentEnvironments[deployment.environment ?? ""]}</Badge>
                        <p className="mt-1 break-all text-xs text-muted">{deployment.environment_url || "Unconfigured"}</p>
                      </td>
                      <td className="p-3">{sharedView
                        ? <Badge tone={deployment.shared_admin?.status === "ready" ? "success" : "neutral"}>
                            {readiness(deployment)}
                          </Badge>
                        : inSettings && deployment.connection_revoked
                          ? <Badge tone="neutral">Revoked</Badge>
                          : inSettings && deployment.connection_check_failed
                          ? <Badge tone="warning">Needs attention</Badge>
                          : <StatusBadge status={deployment.verification} />}</td>
                      <td className="whitespace-nowrap p-3">
                        {sharedView ? formatDateTime(deployment.shared_admin?.last_password_change) : formatDateTime(deployment.last_verified_at)}
                        {inSettings && deployment.connection_check_failed && !deployment.connection_revoked && deployment.last_connection_check &&
                          <p className="text-xs text-muted">Check failed {formatDateTime(deployment.last_connection_check)}</p>}
                      </td>
                      <td className="p-3">
                        {inSettings ? (
                          deployment.can_enroll ? (
                            <Button size="sm" variant="secondary"
                              onClick={() => { setNotice(""); setConnecting(deployment); }}>
                              {deployment.installation_id ? "Connection settings" : "Connect system"}
                            </Button>
                          ) : <span className="text-muted">Unavailable</span>
                        ) : sharedView ? (
                          <Button size="sm" variant="secondary" disabled={deployment.shared_admin?.status !== "ready"}
                            aria-label={`Change shared super-admin password for ${deployment.name}`}
                            onClick={() => setRotation({ deployment, key: crypto.randomUUID() })}>
                            Change password
                          </Button>
                        ) : (
                          <Button size="sm" variant={deployment.last_verified_at ? "primary" : "secondary"}
                            aria-label={`Open accounts for ${deployment.name}`} onClick={() => setSelected(deployment)}>
                            Open accounts
                          </Button>
                        )}
                      </td>
                    </tr>)}
                    {rows.length === 0 && <tr><td colSpan={sharedView ? 6 : 5} className="p-4 text-center text-muted">No deployments match your search.</td></tr>}
                  </tbody>
                </table>
              </div>
              <Pagination page={sharedView ? sharedPage : page} count={sharedView ? matching.length : deployments.data?.count ?? 0}
                hasPrevious={sharedView ? sharedPage > 1 : !!deployments.data?.previous}
                hasNext={sharedView ? sharedPage * pageSize < matching.length : !!deployments.data?.next}
                noun="deployments" onPageChange={setPage} />
            </>
          )}
        </Card>
          </>}
        </>
      ))}
      {sharedView && reviewKey && <Modal title="Review selected systems" onClose={() => { if (!savingReview) setReviewKey(undefined); }}>
        <div className="space-y-4">
          <p className="text-sm text-muted">Confirm to queue a unique password change for each selected system. You can return to view the results.</p>
          {shared.isFetching && <p role="status" className="text-sm text-muted">Checking readiness…</p>}
          {shared.isError && <p role="alert" className="text-sm">Couldn’t refresh readiness. <Button size="sm" onClick={() => void shared.refetch()}>Retry</Button></p>}
          {selectedRows.length !== selection.size && <p role="alert" className="text-sm">Some selected systems are no longer available. Close this review and update your selection.</p>}
          <ul className="max-h-60 divide-y divide-line overflow-y-auto rounded-control border border-line">
            {selectedRows.map((row) => <li key={row.id} className="p-3 text-sm">
              <p className="font-medium">{row.name}</p>
              <p className="break-all text-muted">{deploymentEnvironments[row.environment ?? ""]} · {row.environment_url} · {readiness(row)}</p>
            </li>)}
          </ul>
          {!!unavailable.length && <details className="text-sm">
            <summary>{unavailable.length} matching systems unavailable</summary>
            <ul className="mt-2 max-h-40 space-y-2 overflow-y-auto">
              {unavailable.map((row) => <li key={row.id}>{row.name} · {deploymentEnvironments[row.environment ?? ""]} · {row.environment_url} · {readiness(row)}</li>)}
            </ul>
          </details>}
          <form className="space-y-3" onSubmit={async (event) => {
            event.preventDefault();
            if (savingReview || !reviewKey || selectedRows.length !== selection.size) return;
            const form = event.currentTarget;
            const values = new FormData(form);
            const password = String(values.get("current_password") ?? "");
            const passwordInput = form.elements.namedItem("current_password");
            if (passwordInput instanceof HTMLInputElement) passwordInput.value = "";
            setSavingReview(true);
            setReviewError("");
            try {
              const result = await saveBulkRotationRequest(
                selectedRows.map((row) => row.id), String(values.get("reason") ?? ""), password, reviewKey,
              );
              setReviewKey(undefined);
              setSelection(new Set());
              setNotice(`Rotation request accepted for ${result.target_count} systems.`);
              setBulkResults({ id: result.id });
              void cache.invalidateQueries({ queryKey: ["account-management", "bulk-requests"] });
            } catch (error) {
              setReviewError(firstError(error));
              void shared.refetch();
            } finally {
              setSavingReview(false);
            }
          }}>
            <label className="block text-sm">Reason
              <Input name="reason" required maxLength={500} disabled={savingReview} />
            </label>
            <label className="block text-sm">Your Codverts Ops password
              <Input name="current_password" required type="password" autoComplete="current-password" maxLength={1024} disabled={savingReview} />
            </label>
            {reviewError && <p role="alert" className="text-sm text-red-700">{reviewError}</p>}
            <Button type="submit" disabled={savingReview || shared.isFetching || shared.isError
              || !selectedRows.length || selectedRows.length !== selection.size || selectedRows.some((row) => row.shared_admin?.status !== "ready")}>
              {savingReview ? "Saving…" : "Queue password changes"}
            </Button>
          </form>
        </div>
      </Modal>}
      {bulkResults && me && <BulkRotations operatorId={me.id} initialId={bulkResults.id} onClose={() => setBulkResults(undefined)} />}
      {inSettings && connecting && <EnrollmentDialog deployment={connecting} onClose={() => setConnecting(undefined)}
        onRevoked={() => {
          setNotice(`${connecting.name} connection revoked.`);
          setConnecting(undefined);
          void cache.invalidateQueries({ queryKey: ["account-management"] });
        }}
        onEnrolled={(result) => {
          const access = result.reset_verified ? "Password resets enabled." : "Discovery only.";
          setNotice(`${connecting.name} connected. ${result.verified_accounts} accounts verified. ${access}`);
          setConnecting(undefined);
          void cache.invalidateQueries({ queryKey: ["account-management"] });
        }} />}
      {rotation?.deployment.shared_admin?.account && <ResetDialog
        dialog={{ type: "request", account: rotation.deployment.shared_admin.account, key: rotation.key, rotationOnly: true }}
        deployment={rotation.deployment} onClose={() => setRotation(undefined)}
        onSaved={(message) => {
          setNotice(message);
          setRotation(undefined);
          void cache.invalidateQueries({ queryKey: ["account-management", "deployments"] });
        }} />}
    </div>
  );
}
