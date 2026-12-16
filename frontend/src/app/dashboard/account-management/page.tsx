"use client";

import { Suspense, useDeferredValue, useLayoutEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { isAxiosError } from "axios";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, RefreshCw, Settings, Layers, ShieldCheck, CircleAlert } from "lucide-react";
import "./enterprise.css";
import { SummaryCards } from "./summary-cards";
import { AdministratorEmails } from "./administrator-emails";
import { SystemActions } from "./system-actions";
import {
  useAccountVerification,
  connectionKey,
  canVerifyAccount,
  VerificationBadge,
  verificationLabels,
} from "./account-verification";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { PageHeader } from "@/components/ui/page-header";
import { Pagination } from "@/components/ui/pagination";
import { fetchAdministratorEmails, fetchManagedDeployments, fetchOperatorAccess, fetchVerificationOverview, operatorAccessKey, refreshManagedDeployment, saveBulkRotationRequest, saveAlternativeBulkRotation, requestAlternativeRotation, type DeploymentAccess } from "@/lib/account-management-api";
import { deploymentEnvironments } from "@/lib/systems-api";
import { fetchMe } from "@/lib/auth";
import { firstError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

import { DeploymentWorkspace, ResetDialog, PasswordField } from "./workspace";
import { BulkRotations } from "./bulk-rotations";
import { AlternativeRotationResults } from "./alternative-rotation-results";
import { BulkRotationWorkspace } from "./bulk-rotation-workspace";
import { EnrollmentDialog } from "./enrollment-dialog";
import { ResetHistory } from "./reset-history";
import { recoverRotation } from "@/lib/account-management-api";
import { AlternativeRotationHistory } from "./alternative-rotation-history";
import { PasswordVault } from "./password-vault";
import {
  readPendingRotation,
  recordPendingRotation,
  clearPendingRotation,
  type PendingRotation,
} from "./rotation-recovery";

const readinessLabels: Record<NonNullable<DeploymentAccess["shared_admin"]>["status"], string> = {
  ready: "Ready",
  unverified: "Shared account not found",
  stale: "Check needed",
  unavailable: "Inactive",
  protected: "Protected account",
  not_eligible: "Account cannot be changed",
  not_configured: "Password changes disabled",
  permission_required: "No permission to change password",
};

function readiness(deployment: DeploymentAccess) {
  const status = deployment.shared_admin?.status ?? "unverified";
  if (status === "unverified" && !deployment.last_verified_at) return "Not connected";
  return readinessLabels[status];
}

function readinessHelp(deployment: DeploymentAccess) {
  switch (readiness(deployment)) {
    case "Ready": return "You can change the shared administrator password.";
    case "Not connected": return "Ask a technical administrator to connect this system.";
    case "Shared account not found": return "Ask a technical administrator to confirm the shared account on this system.";
    case "Check needed": return deployment.can_check_connection
      ? "Use Check now to see if password changes are available."
      : "Ask a technical administrator to check the connection.";
    case "Inactive": return "The system or account is inactive. Ask the system owner to confirm its status.";
    case "Protected account": return "This account is reserved for recovery.";
    case "Account cannot be changed": return "This system does not allow password changes for this account.";
    case "Password changes disabled": return "Ask a technical administrator to enable password changes for this system.";
    default: return "Ask an administrator for permission to change passwords on this system.";
  }
}

function connectionCheckTime(deployment: DeploymentAccess) {
  const checkedAt = deployment.last_connection_check ?? deployment.last_verified_at;
  return checkedAt ? formatDateTime(checkedAt) : "No check recorded";
}

async function fetchSharedDeployments(signal: AbortSignal) {
  const rows = new Map<number, DeploymentAccess>();
  for (let page = 1; ; page++) {
    const result = await fetchManagedDeployments(page, "", signal, true);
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
    refetchInterval: 60000,
    refetchOnWindowFocus: true,
  });
  const [emailMode, setEmailMode] = useState<"saved" | "manual">("saved");
  const [savedEmailId, setSavedEmailId] = useState<number>();
  const [manualEmail, setManualEmail] = useState("");

  const administratorEmails = useQuery({
    queryKey: ["account-management", "administrator-emails", me?.id],
    queryFn: ({ signal }) => fetchAdministratorEmails(signal),
    enabled: !!me && !!access.data?.has_access,
    refetchInterval: 60000,
    refetchOnWindowFocus: true,
  });

  const activeEmails = (administratorEmails.data ?? []).filter(
    (entry) => entry.is_active,
  );

  const selectedEmail = savedEmailId === undefined
    ? activeEmails.find((entry) => entry.is_default)
    : activeEmails.find((entry) => entry.id === savedEmailId);

  const administratorEmail = emailMode === "saved"
    ? selectedEmail?.email ?? ""
    : manualEmail.trim().toLowerCase();

  const [search, setSearch] = useState("");
  const [environmentFilter, setEnvironmentFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("");
  const [detailsId, setDetailsId] = useState<number>();
  const [selection, setSelection] = useState<Set<number>>(() => new Set());
  const [bulkResults, setBulkResults] = useState<{ id?: string }>();
  const [alternativeResult, setAlternativeResult] = useState<{
    id: string;
    bulk: boolean;
  }>();
  const [checkTargets, setCheckTargets] = useState<DeploymentAccess[]>();
  const [checkProgress, setCheckProgress] = useState<number>();
  const [checkError, setCheckError] = useState("");
  const [reviewKey, setReviewKey] = useState<string>();
  const [savingReview, setSavingReview] = useState(false);
  const submissionLock = useRef(false);
  const submissionGeneration = useRef(0);
  const recovery = useQuery({
    queryKey: ["rotation-recovery", me?.id],
    queryFn: () => readPendingRotation(me!.id),
    enabled: !!me,
    retry: false,
    staleTime: 0,
    refetchOnWindowFocus: true,
  });

  const uncertainSubmission =
    recovery.isPending || recovery.isError || !!recovery.data;

  const hasAccountAccess =
    !!me && !!access.data?.has_access &&
    !sessionError && !access.isError;

  function beginRecovery(pending: PendingRotation) {
    if (!me || !hasAccountAccess) {
      throw new Error("Account Management access is unavailable.");
    }

    recordPendingRotation(me.id, pending);
  }

  function finishRecovery(operatorId: number, key: string) {
    clearPendingRotation(operatorId, key);
  }

  const [recovering, setRecovering] = useState(false);
  const [recoveryMessage, setRecoveryMessage] = useState("");

  async function resolvePendingRotation() {
    if (!me || !hasAccountAccess || !recovery.data || recovering) return;

    const operatorId = me.id;
    const pending = recovery.data;
    const generation = submissionGeneration.current;

    setRecovering(true);
    setRecoveryMessage("");

    try {
      const result = await recoverRotation(pending.key, pending.mode);

      if (generation !== submissionGeneration.current) return;

      if (result.status !== "found") {
        setRecoveryMessage(
          "The request has not been located. Do not submit another password change until it has been resolved.",
        );
        return;
      }

      if (result.mode !== pending.mode) {
        setRecoveryMessage("The recovered request does not match.");
        return;
      }

      finishRecovery(operatorId, pending.key);

      void cache.invalidateQueries({
        queryKey: ["rotation-recovery", operatorId],
      });

      void cache.invalidateQueries({
        queryKey: ["account-management"],
      });

      setNotice("Previous password change request recovered.");

      if (result.mode === "shared-bulk") {
        setBulkResults({ id: result.id });
      } else {
        setAlternativeResult({
          id: result.id,
          bulk: result.mode === "alternative-bulk",
        });
      }
    } catch {
      if (generation === submissionGeneration.current) {
        setRecoveryMessage(
          "Recovery is unavailable. Your request reference has been retained.",
        );
      }
    } finally {
      setRecovering(false);
    }
  }
  const [reviewError, setReviewError] = useState("");
  const [bulkReason, setBulkReason] = useState("Routine password change");
  const [bulkCustomReason, setBulkCustomReason] = useState("");
  const effectiveBulkReason = bulkReason === "Other"
    ? bulkCustomReason.trim()
    : bulkReason;
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<DeploymentAccess>();
  const [rotation, setRotation] = useState<{ deployment: DeploymentAccess; key: string }>();
  const [connecting, setConnecting] = useState<DeploymentAccess>();
  const [checkOnly, setCheckOnly] = useState(false);
  const [attentionOverride, setNeedsAttention] = useState<boolean>();
  const [settingsOverride, setSettingsOpen] = useState<boolean>();
  const needsAttention = attentionOverride ?? params.get("attention") === "1";
  const settingsOpen = settingsOverride ?? params.get("view") === "integration";
  const [view, setView] = useState<"shared" | "history" | "vault">("shared");
  const [historyMode, setHistoryMode] = useState<
    "shared" | "alternative"
  >("shared");
  const [notice, setNotice] = useState("");
  const cache = useQueryClient();
  const query = useDeferredValue(search.trim());
  const inSettings = settingsOpen && !!access.data?.can_manage_connectors;
  const sharedView = !inSettings && view === "shared";
  const showHistory = !inSettings && view === "history";
  const showVault = !inSettings && view === "vault";
  const canAccessVault =
    hasAccountAccess && access.data?.can_view_password_vault === true;
  const deployments = useQuery({
    queryKey: ["account-management", "deployments", me?.id, page, query, sharedView, inSettings && needsAttention],
    queryFn: ({ signal }) => fetchManagedDeployments(page, query, signal, sharedView, inSettings && needsAttention),
    enabled: !!access.data?.has_access && !selected && !showHistory && !showVault && !sharedView,
  });

  const shared = useQuery({
    queryKey: ["account-management", "deployments", me?.id, "shared"],
    queryFn: ({ signal }) => fetchSharedDeployments(signal),
    enabled: !!access.data?.has_access && !selected && sharedView,
    refetchInterval: 60000,
    refetchOnWindowFocus: true,
  });
  const invalidManualEmail =
    emailMode === "manual" &&
    manualEmail.length > 0 &&
    !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(administratorEmail);

  const supportedAdministrator =
    !!me &&
    !!access.data?.has_access &&
    !access.isError &&
    !sessionError &&
    administratorEmail === "codverts@gmail.com" &&
    !administratorEmails.isError &&
    !administratorEmails.isPending;

  const canLookupAdministrator =
    !!me &&
    !!access.data?.has_access &&
    !access.isError &&
    !sessionError &&
    !shared.isError &&
    !!administratorEmail &&
    !invalidManualEmail &&
    !administratorEmails.isError &&
    !administratorEmails.isPending;

  const verificationScope = JSON.stringify([
    me?.id,
    administratorEmail,
    (shared.data ?? []).map(connectionKey).sort(),
  ]);

  const verification = useAccountVerification(
    verificationScope,
    administratorEmail,
    canLookupAdministrator && sharedView && !supportedAdministrator,
    true,
  );

  const readyCount = supportedAdministrator
    ? shared.data?.filter((row) => row.shared_admin?.status === "ready").length ?? 0
    : 0;

  function resetEmailSelection() {
    submissionGeneration.current += 1;
    verification.clear();
    setSelection(new Set());
    setRotation(undefined);
    setReviewKey(undefined);
    setCheckTargets(undefined);
    setDetailsId(undefined);
    setStatusFilter("");
    setPage(1);
    setNotice("");
  }
  const administratorScope = JSON.stringify([
    me?.id,
    administratorEmail,
    supportedAdministrator,
    !!access.data?.has_access,
    sessionError,
    access.isError,
    canLookupAdministrator,
    emailMode,
    sharedView,
  ]);

  useLayoutEffect(() => {
    submissionGeneration.current += 1;

    return () => {
      submissionGeneration.current += 1;
    };
  }, [administratorScope]);

  const [previousAdministratorScope, setPreviousAdministratorScope] =
    useState(administratorScope);

  if (previousAdministratorScope !== administratorScope) {
    setPreviousAdministratorScope(administratorScope);
    setAlternativeResult(undefined);
    setBulkResults(undefined);
    setSelection(new Set());
    setRotation(undefined);
    setReviewKey(undefined);
    setCheckTargets(undefined);
    setDetailsId(undefined);
    setStatusFilter("");
    setReviewError("");
    setCheckError("");
    setPage(1);
    setNotice("");
  }

  const searchText = query.toLowerCase();
  const matching = (shared.data ?? []).filter((row) =>
    [row.name, row.client, row.environment_url].some((value) => value.toLowerCase().includes(searchText))
    && (!statusFilter || (
      supportedAdministrator
        ? (statusFilter === "attention"
          ? row.shared_admin?.status !== "ready"
          : readiness(row) === statusFilter)
        : verification.statusFor(row) === statusFilter
    ))
    && (environmentFilter === "all" || row.environment === environmentFilter));
  const sharedPage = Math.min(page, Math.max(1, Math.ceil(matching.length / pageSize)));
  const current = sharedView ? shared : deployments;
  const rows = sharedView ? matching.slice((sharedPage - 1) * pageSize, sharedPage * pageSize) : deployments.data?.results ?? [];
  const selectionLimit = supportedAdministrator ? 1000 : 100;

  function canRotateAccount(row: DeploymentAccess) {
    if (supportedAdministrator) {
      return row.shared_admin?.status === "ready";
    }

    return canLookupAdministrator
      && canVerifyAccount(row)
      && verification.statusFor(row) === "found";
  }

  const eligible = matching.filter(canRotateAccount);
  const selectedRows = matching.filter((row) => selection.has(row.id));
  const allSelected = eligible.length > 0 && eligible.every((row) => selection.has(row.id));
  const checkable = matching.filter((row) => row.can_check_connection);
  const verifiable = matching.filter(canVerifyAccount);

  const foundCount = (shared.data ?? []).filter(
    (row) => verification.statusFor(row) === "found",
  ).length;

  const uncheckedCount = (shared.data ?? []).filter(
    (row) => ["unchecked", "checking"].includes(verification.statusFor(row)),
  ).length;

  const attentionCount =
    (shared.data?.length ?? 0) - foundCount - uncheckedCount;
  const tableCell = `border-r border-line last:border-r-0 ${sharedView ? "px-2.5 py-1.5 align-middle" : "p-3"}`;
  const visibleSelected = rows.filter((row) => selection.has(row.id)).length;
  const detail = shared.data?.find((row) => row.id === detailsId);
  const canReview = !savingReview
    && !uncertainSubmission
    && sharedView
    && !shared.isError
    && !shared.isFetching
    && !verification.busy
    && selectedRows.length > 0
    && selectedRows.length === selection.size
    && selectedRows.length <= selectionLimit
    && selectedRows.every(canRotateAccount);

  const currentRotationDeployment = shared.data?.find(
    (row) => row.id === rotation?.deployment.id,
  );

  const canSubmitAlternative = !savingReview
    && !uncertainSubmission
    && !!rotation
    && sharedView
    && !supportedAdministrator
    && !!currentRotationDeployment
    && connectionKey(currentRotationDeployment) === connectionKey(rotation.deployment)
    && canRotateAccount(currentRotationDeployment)
    && !shared.isFetching
    && !shared.isError
    && !verification.busy;

  function filterByStatus(status: string) {
    setStatusFilter(status);
    setPage(1);
    setSelection(new Set());
  }

  async function checkConnections(password: string, targets: DeploymentAccess[]) {
    setCheckError("");
    setCheckProgress(0);
    setNotice("");
    let passed = 0;
    let failed = 0;
    let stopped = false;
    try {
      for (const target of targets) {
        try {
          await refreshManagedDeployment(target.id, password);
          passed++;
        } catch (error) {
          if (isAxiosError(error) && [401, 403, 429].includes(error.response?.status ?? 0)) {
            setCheckError(firstError(error));
            stopped = true;
            break;
          }
          failed++;
        }
        setCheckProgress(passed + failed);
      }
      if (!stopped) {
        setCheckTargets(undefined);
        setNotice(`Connection checks finished. ${passed} verified · ${failed} could not be verified.`);
      } else if (passed || failed) {
        setNotice(`Connection checks paused. ${passed} verified · ${failed} could not be verified · ${targets.length - passed - failed} unchecked.`);
        setCheckTargets(targets.slice(passed + failed));
      }
    } finally {
      setCheckProgress(undefined);
      if (passed || failed) void cache.invalidateQueries({ queryKey: ["account-management"] });
    }
  }

  function checkConnection(deployment: DeploymentAccess) {
    setDetailsId(undefined);
    setCheckOnly(true);
    setNotice("");
    setConnecting(deployment);
  }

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
    <div className="account-management-enterprise min-w-0 space-y-3 bg-page px-4 py-3 sm:px-5">
      <PageHeader title={inSettings ? "Integration settings" : "Account Management"}
        actions={!selected && access.data?.can_manage_connectors && (
          inSettings ? (
            <Button size="sm" variant="ghost" onClick={() => showSettings(false)}>
              <ArrowLeft size={16} /> Back to Account Management
            </Button>
          ) : (
            <Button size="sm" variant="secondary" onClick={() => showSettings(true)}>
              <Settings size={16} /> Settings
            </Button>
          )
        )} />
      {notice && <p role="status" className="text-sm text-green-700">{notice}</p>}
      {hasAccountAccess && (recovery.isError || !!recovery.data) && (
        <div role="alert"
          className="space-y-2 rounded-card border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
          <p className="font-semibold">
            Password change request requires verification
          </p>
          <p>
            The server may have accepted your previous request.
            Check Activity history before attempting another password change.
            A missing history record does not confirm that the request failed.
          </p>
          <Button size="sm" variant="secondary"
            disabled={savingReview}
            onClick={() => {
              setSettingsOpen(false);
              setView("history");
              setHistoryMode(
                recovery.data?.mode === "shared-bulk"
                  ? "shared"
                  : "alternative",
              );
              setPage(1);
            }}>
            Open activity history
          </Button>
          <Button
            size="sm"
            variant="secondary"
            disabled={recovering || savingReview || !recovery.data}
            onClick={() => void resolvePendingRotation()}
          >
            {recovering ? "Checking request…" : "Recover request"}
          </Button>
          {recoveryMessage && (
            <p role="status">{recoveryMessage}</p>
          )}
        </div>
      )}
      {sessionError && <p role="alert">Couldn’t load your session. Sign in again to continue.</p>}
      {!sessionError && access.isPending && <p role="status">Checking deployment access…</p>}
      {access.isError && <p role="alert">Couldn’t check access. <Button size="sm" onClick={() => void access.refetch()}>Retry</Button></p>}
      {access.data && !access.data.has_access && <Card>You don’t have access to manage accounts on any systems.</Card>}
      {hasAccountAccess && (selected && me ? (
        <>
          <Button size="sm" variant="ghost" onClick={() => setSelected(undefined)}><ArrowLeft size={16} /> Back to deployments</Button>
          <DeploymentWorkspace key={selected.id} deployment={selected} operatorId={me.id} />
        </>
      ) : (
        <>
          {!inSettings && (
            <nav
              aria-label="Account Management views"
              className="flex flex-wrap items-center gap-5 border-b border-line"
            >
              {([
                ["shared", "Systems"],
                ["history", "Activity history"],
                ["vault", "Password vault"],
              ] as const)
                .filter(([key]) => key !== "vault" || canAccessVault)
                .map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  aria-current={view === key ? "page" : undefined}
                  onClick={() => {
                    setView(key);
                    setPage(1);
                    setNotice("");
                  }}
                  className={`border-b-2 px-1 py-2 text-sm font-medium
                    transition-colors focus-visible:outline-2
                    focus-visible:outline-brand-600 ${
                      view === key
                        ? "border-brand-600 text-brand-700"
                        : "border-transparent text-muted hover:text-ink"
                    }`}
                >
                  {label}
                </button>
              ))}
            </nav>
          )}
          {showVault ? (
            canAccessVault && me ? (
              <PasswordVault key={me.id} operatorId={me.id} />
            ) : (
              <Card>Password vault access is restricted.</Card>
            )
          ) : showHistory && me ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="font-semibold">Account history</h2>
                <Select
                  aria-label="Administrator history type"
                  className="max-w-xs"
                  value={historyMode}
                  onChange={(event) => {
                    setHistoryMode(event.target.value as "shared" | "alternative");
                    setBulkResults(undefined);
                    setAlternativeResult(undefined);
                  }}
                >
                  <option value="shared">Shared administrator and staff</option>
                  <option value="alternative">Alternative administrators</option>
                </Select>
              </div>

              {historyMode === "alternative" ? (
                <AlternativeRotationHistory
                  key={me.id}
                  operatorId={me.id}
                  onOpen={(id, bulk) => setAlternativeResult({ id, bulk })}
                />
              ) : (
                <ResetHistory
                  key={me.id}
                  operatorId={me.id}
                  canManageConnectors={!!access.data?.can_manage_connectors}
                />
              )}
            {historyMode === "shared" && (<BulkRotationWorkspace
              operatorId={me.id}
              onOpen={(id) => setBulkResults({ id })}
              onCreate={() => {
                setView("shared");
                setPage(1);
                setNotice("");
                setSelection(new Set());
                setSearch("");
                setEnvironmentFilter("all");
                setStatusFilter("Ready");
              }}
            />)}
            </div>
          ) : <>
           {sharedView && !supportedAdministrator && shared.data && (
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {[
                { label: "Total systems", count: shared.data.length, color: "#17a2b8", icon: Layers },
                { label: "Accounts found", count: foundCount, color: "#2e9b78", icon: ShieldCheck },
                { label: "Not verified", count: uncheckedCount, color: "#64748b", icon: RefreshCw },
                { label: "Needs attention", count: attentionCount, color: "#fd7e14", icon: CircleAlert },
              ].map(({ label, count, color, icon: Icon }) => (
                <div key={label}
                  className="relative overflow-hidden rounded-card p-4 text-white shadow-sm"
                  style={{ backgroundColor: color }}>
                  <Icon className="absolute right-3 top-3 h-12 w-12 opacity-20" aria-hidden="true" />
                  <p className="text-3xl font-bold">{count}</p>
                  <p className="mt-1 text-sm">{label}</p>
                </div>
              ))}
            </div>
          )}
          {sharedView && supportedAdministrator && shared.data && (
  <SummaryCards
    total={shared.data.length}
    ready={readyCount}
    selected={statusFilter}
    onSelect={filterByStatus}
  />
)}
          {!sharedView && overview.data && (
            <div className="grid gap-4 sm:grid-cols-3">
              {[
                { label: "Deployments", count: overview.data.total, color: "#17a2b8", icon: Layers },
                { label: "Recently verified", count: overview.data.verified, color: "#2e9b78", icon: ShieldCheck },
                { label: "Require verification", count: overview.data.needs_verification, color: "#fd7e14", icon: CircleAlert },
              ].map(({ label, count, color, icon: Icon }) => (
                <div key={label}
                  className="relative overflow-hidden rounded-card p-4 text-white shadow-sm"
                  style={{ backgroundColor: color }}>
                  <Icon className="absolute right-3 top-3 h-14 w-14 opacity-20" aria-hidden="true" />
                  <p className="text-3xl font-bold">{count}</p>
                  <p className="mt-1 text-sm">{label}</p>
                </div>
              ))}
            </div>
          )}
        {inSettings && me && (
          <AdministratorEmails operatorId={me.id} />
        )}
        <Card className="min-w-0 space-y-3 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            {sharedView ? <div>
              <h2 className="font-semibold">Managed systems</h2>

            </div> : <h2 className="font-semibold">Deployments</h2>}
            {sharedView && <div className="flex flex-wrap gap-2">
              {supportedAdministrator ? (
                <Button size="sm" variant="secondary" disabled={!checkable.length || shared.isFetching}
                  onClick={() => { setCheckTargets(checkable); setCheckError(""); }}>
                  Check connections
                </Button>
              ) : (
                <Button size="sm" variant="secondary"
                  disabled={!canLookupAdministrator || !verifiable.length || verification.busy || shared.isFetching}
                  onClick={() => {
                    if (window.confirm(`Verify the selected email on ${verifiable.length} matching systems? No passwords will be changed.`)) {
                      void verification.verify(verifiable);
                    }
                  }}>
                  {verification.busy ? "Verifying…" : "Verify accounts"}
                </Button>
              )}
              <Button size="sm" variant="ghost" disabled={shared.isFetching}
                aria-describedby="saved-status-help" onClick={() => {
                  verification.clear();
                  void shared.refetch();
                }}>
                <RefreshCw size={14} aria-hidden="true" />
                {shared.isFetching ? "Refreshing…" : "Refresh statuses"}
              </Button>
            </div>}
            {inSettings && <Button size="sm" variant="secondary" disabled={current.isFetching}
              title="Reload the latest saved connection statuses" onClick={() => void current.refetch()}>
              {current.isFetching ? "Refreshing…" : "Refresh connections"}
            </Button>}
          </div>
          {sharedView && (
            <div className="space-y-2 border-b border-line pb-3">
              <p className="text-sm font-medium">Administrator email</p>

              <div className="grid gap-2 sm:grid-cols-[180px_minmax(0,360px)]">
                <Select
                  aria-label="Administrator email source"
                  value={emailMode}
                  onChange={(event) => {
                    resetEmailSelection();
                    setEmailMode(event.target.value as "saved" | "manual");
                  }}>
                  <option value="saved">Saved email</option>
                  <option value="manual">Manual email</option>
                </Select>

                {emailMode === "saved" ? (
                  <Select
                    aria-label="Saved administrator email"
                    value={selectedEmail?.id ?? ""}
                    disabled={administratorEmails.isPending || administratorEmails.isError}
                    onChange={(event) => {
                      resetEmailSelection();
                      setSavedEmailId(Number(event.target.value));
                    }}>
                    <option value="" disabled>Select administrator email</option>
                    {activeEmails.map((entry) => (
                      <option key={entry.id} value={entry.id}>
                        {entry.email}{entry.is_default ? " (Default)" : ""}
                      </option>
                    ))}
                  </Select>
                ) : (
                  <Input
                    type="email"
                    aria-label="Manual administrator email"
                    placeholder="Enter administrator email"
                    autoComplete="off"
                    maxLength={254}
                    value={manualEmail}
                    onChange={(event) => {
                      resetEmailSelection();
                      setManualEmail(event.target.value);
                    }}
                  />
                )}
              </div>

              {administratorEmails.isError && (
                <p role="alert" className="text-sm text-red-700">
                  Could not load administrator emails.
                  <Button size="sm" variant="ghost"
                    onClick={() => void administratorEmails.refetch()}>
                    Retry
                  </Button>
                </p>
              )}

              {invalidManualEmail && (
                <p role="alert" className="text-xs text-red-700">
                  Enter a valid email address.
                </p>
              )}

              {!invalidManualEmail && !supportedAdministrator && administratorEmail && (
                <p role="status" className="text-xs text-muted">
                  Verify administrator eligibility before selecting systems for password changes.
                </p>
              )}
            </div>
          )}

          {sharedView && <p id="saved-status-help" className="sr-only">
            Check connections verifies matching systems. Refresh statuses reloads saved results.
          </p>}
          <div className={sharedView ? "grid gap-2 sm:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_minmax(0,1fr)]" : "flex flex-wrap gap-2"}>
            <Input type="search" aria-label="Search systems" placeholder="Search systems…" maxLength={150}
              className={sharedView ? "min-w-0" : "max-w-xs"} value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); setSelection(new Set()); }} />
            {sharedView && <>
            <Select className="min-w-0" aria-label="Environment" value={environmentFilter} onChange={(event) => {
              setEnvironmentFilter(event.target.value); setPage(1); setSelection(new Set());
            }}>
              <option value="all">All environments</option>
              {Object.entries(deploymentEnvironments).map(([value, label]) =>
                <option key={value} value={value}>{label}</option>)}
            </Select>
            <Select className="min-w-0" aria-label="Status" value={statusFilter}
              onChange={(event) => filterByStatus(event.target.value)}>
              <option value="">All statuses</option>
              {supportedAdministrator ? <>
                <option value="attention">Needs attention</option>
                {["Not connected", ...Object.values(readinessLabels)].map((label) =>
                  <option key={label} value={label}>{label}</option>)}
              </> : Object.entries(verificationLabels).map(([value, label]) =>
                <option key={value} value={value}>{label}</option>)}
            </Select>
            </>}
          </div>
          {inSettings && <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={needsAttention} onChange={(event) => {
              setNeedsAttention(event.target.checked); setPage(1);
            }} />
            Needs attention only
          </label>}
          {sharedView && <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
            <div className="flex flex-wrap items-center gap-2">
              <Button size="sm" disabled={!canReview} onClick={() => { setReviewError(""); setBulkReason("Routine password change"); setBulkCustomReason(""); setReviewKey(crypto.randomUUID()); void shared.refetch(); }}>
                Change passwords
              </Button>
              {selection.size > 0 && <Button size="sm" variant="ghost" onClick={() => setSelection(new Set())}>Clear selection</Button>}
            </div>
            <span aria-live="polite" className="text-xs text-muted">
              {selection.size
                ? `${allSelected ? "All " : ""}${selection.size} selected (${visibleSelected} on this page)`
                : "No systems selected"}
            </span>
          </div>}
          {sharedView && eligible.length > selectionLimit && (
            <p role="status" className="text-xs text-muted">
              Select up to {selectionLimit} systems per password change request.
            </p>
          )}
          {sharedView && selection.size > 0 && !canReview && <p role="status" className="text-xs text-amber-900">
            A selected system is no longer ready. Clear the selection or remove that system to continue.
          </p>}
          {sharedView && supportedAdministrator && shared.data && !shared.isError && eligible.length === 0 && <p role="status"
            className="rounded-control bg-amber-50 px-3 py-2 text-sm text-amber-900">
            {readyCount ? "No ready systems match these filters. Choose All statuses or adjust your search."
              : "No systems are ready for a password change. Check connections or review systems that need attention."}
          </p>}
          {!supportedAdministrator && sharedView && verification.progress && (
            <div className="flex items-center justify-between gap-2">
              <p role="status" className="text-xs text-muted">
                Checked {verification.progress.completed} of {verification.progress.total} systems.
              </p>
              <Button size="sm" variant="secondary"
                onClick={() => verification.clear()}>
                Cancel verification
              </Button>
            </div>
          )}
          {!supportedAdministrator && sharedView && verification.message && (
            <p role="alert" className="text-xs text-red-700">{verification.message}</p>
          )}
          {current.isPending && <p role="status">Loading systems…</p>}
          {current.isError && <p role="alert">Couldn’t load systems. <Button size="sm" onClick={() => void current.refetch()}>Retry</Button></p>}
          {current.data && (
            <>
              <div className="overflow-x-auto rounded-card border border-line" role="region" aria-label={sharedView ? "Managed systems" : "Deployments"} tabIndex={0}>
                <table className="w-full min-w-[36rem] text-left text-sm">
                  <thead className="bg-gray-50 text-xs text-muted"><tr>
                    {sharedView && <th scope="col" className={tableCell}>
                      <input type="checkbox" className="align-middle" aria-label="Select all ready systems across matching pages"
                        title="Select all ready systems across matching pages" checked={allSelected}
                        ref={(input) => { if (input) input.indeterminate = selection.size > 0 && !allSelected; }}
                        disabled={!eligible.length || eligible.length > selectionLimit || savingReview} onChange={(event) => setSelection(event.target.checked
                          ? new Set(eligible.map((row) => row.id)) : new Set())} />
                    </th>}
                    {["System / client", "Environment", sharedView ? "Status" : "Connection",
                      sharedView ? "Last password change" : "Last verified", "Action"].map((column) => <th key={column} scope="col" className={tableCell}>{column}</th>)}
                  </tr></thead>
                  <tbody className="divide-y divide-line">
                    {rows.map((deployment) => <tr key={deployment.id} className="transition-colors hover:bg-brand-50/40">
                      {sharedView && <td className={tableCell}><input type="checkbox" className="align-middle"
                        aria-label={`Select ${deployment.name}, ${deployment.environment_url}`}
                        checked={selection.has(deployment.id)}
                        disabled={savingReview || (
                          !selection.has(deployment.id) &&
                          (!canRotateAccount(deployment) || selection.size >= selectionLimit)
                        )}
                        onChange={(event) => {
                          const checked = event.target.checked;
                          setSelection((previous) => {
                            const next = new Set(previous);
                            if (checked && next.size < selectionLimit) next.add(deployment.id);
                            else next.delete(deployment.id);
                            return next;
                          });
                        }} /></td>}
                      <td className={tableCell}><p className="font-semibold">{deployment.name}</p><p className="text-xs text-muted">{deployment.client}</p></td>
                      <td className={`max-w-52 ${tableCell}`}>
                        <Badge>{deploymentEnvironments[deployment.environment ?? ""]}</Badge>
                        <p className="mt-1 break-all text-xs text-muted">{deployment.environment_url || "Unconfigured"}</p>
                      </td>
                      <td className={tableCell}>{sharedView
                        ? !supportedAdministrator
                          ? <VerificationBadge status={verification.statusFor(deployment)} />
                          : <span className={`inline-flex items-center rounded-sm px-2.5 py-0.5 text-xs font-medium text-white ${
                            !supportedAdministrator
                              ? "bg-gray-600"
                              : deployment.shared_admin?.status === "ready"
                              ? "bg-green-700"
                              : deployment.last_verified_at && readiness(deployment) !== "Protected account"
                                ? "bg-amber-800"
                                : "bg-gray-600"
                          }`}>
                            {supportedAdministrator ? readiness(deployment) : "Not verified"}
                          </span>
                        : inSettings && deployment.connection_revoked
                          ? <Badge tone="neutral">Revoked</Badge>
                          : inSettings && deployment.connection_check_failed
                          ? <span className="inline-flex rounded-sm bg-amber-800 px-2.5 py-0.5 text-xs font-medium text-white">Needs attention</span>
                          : <span className={`inline-flex rounded-sm px-2.5 py-0.5 text-xs font-medium text-white ${
                            deployment.verification === "verified"
                              ? "bg-green-700"
                              : deployment.verification === "stale"
                                ? "bg-amber-800"
                                : "bg-gray-600"
                          }`}>
                            {deployment.verification.charAt(0).toUpperCase() + deployment.verification.slice(1).replaceAll("_", " ")}
                          </span>}</td>
                      <td className={`whitespace-nowrap ${tableCell}`}>
                        {sharedView ? (supportedAdministrator ? formatDateTime(deployment.shared_admin?.last_password_change) : "-") : formatDateTime(deployment.last_verified_at)}
                        {inSettings && deployment.connection_check_failed && !deployment.connection_revoked && deployment.last_connection_check &&
                          <p className="text-xs text-muted">Check failed {formatDateTime(deployment.last_connection_check)}</p>}
                      </td>
                      <td className={tableCell}>
                        {inSettings ? (
                          deployment.can_enroll ? (
                            <Button size="sm" variant="secondary"
                              onClick={() => { setCheckOnly(false); setNotice(""); setConnecting(deployment); }}>
                              {deployment.installation_id ? "Connection settings" : "Connect system"}
                            </Button>
                          ) : <span className="text-muted">Unavailable</span>
                        ) : sharedView ? (
                          !supportedAdministrator ? (
                            canVerifyAccount(deployment) ? (
                              <div className="flex flex-wrap items-center gap-2">
                              <Button size="sm" variant="secondary"
                                disabled={!canLookupAdministrator || verification.busy || shared.isFetching}
                                onClick={() => void verification.verify([deployment])}>
                                {verification.statusFor(deployment) === "checking"
                                  ? "Verifying…"
                                  : verification.statusFor(deployment) === "unchecked"
                                    ? "Verify account"
                                    : "Verify again"}
                              </Button>
                              {canRotateAccount(deployment) && (
                                <Button size="sm"
                                  disabled={verification.busy || shared.isFetching || savingReview || uncertainSubmission}
                                  onClick={() => {
                                    setReviewError("");
                                    setRotation({
                                      deployment,
                                      key: crypto.randomUUID(),
                                    });
                                  }}>
                                  Change password
                                </Button>
                              )}
                              </div>
                            ) : <span className="text-xs text-muted">Unavailable</span>
                          ) : <SystemActions
                            name={deployment.name}
                            canRotate={supportedAdministrator && !uncertainSubmission && deployment.shared_admin?.status === "ready"}
                            canCheck={supportedAdministrator && deployment.can_check_connection}
                            canConnect={
                              !!access.data?.can_manage_connectors &&
                              !!deployment.can_enroll &&
                              !deployment.installation_id
                            }
                            onConnect={() => {
                              setCheckOnly(false);
                              setNotice("");
                              setSettingsOpen(true);
                              setConnecting(deployment);
                            }}
                            onRotate={() => setRotation({
                              deployment,
                              key: crypto.randomUUID(),
                            })}
                            onCheck={() => checkConnection(deployment)}
                            onDetails={() => setDetailsId(deployment.id)}
                          />
                        ) : (
                          <Button size="sm" variant={deployment.last_verified_at ? "primary" : "secondary"}
                            aria-label={`Open accounts for ${deployment.name}`} onClick={() => setSelected(deployment)}>
                            Open accounts
                          </Button>
                        )}
                      </td>
                    </tr>)}
                    {rows.length === 0 && <tr><td colSpan={sharedView ? 6 : 5} className="p-4 text-center text-muted">No systems match your filters.</td></tr>}
                  </tbody>
                </table>
              </div>
              <Pagination page={sharedView ? sharedPage : page} count={sharedView ? matching.length : deployments.data?.count ?? 0}
                hasPrevious={sharedView ? sharedPage > 1 : !!deployments.data?.previous}
                hasNext={sharedView ? sharedPage * pageSize < matching.length : !!deployments.data?.next}
                noun="deployments" onPageChange={setPage}
                summary={sharedView ? <span className="pr-2 text-xs">
                  {matching.length ? `${(sharedPage - 1) * pageSize + 1}–${Math.min(sharedPage * pageSize, matching.length)} of ${matching.length} systems` : "0 systems"}
                </span> : undefined} />
            </>
          )}
        </Card>
          </>}
        </>
      ))}
      {sharedView && supportedAdministrator && checkTargets && <Modal title="Check connections" onClose={() => {
        if (checkProgress === undefined) setCheckTargets(undefined);
      }}>
        <form className="space-y-3" onSubmit={(event) => {
          event.preventDefault();
          if (checkProgress !== undefined) return;
          const form = event.currentTarget;
          const password = String(new FormData(form).get("current_password") ?? "");
          form.reset();
          void checkConnections(password, checkTargets);
        }}>
          <p className="text-sm text-muted">
            Check {checkTargets.length} connected {checkTargets.length === 1 ? "system" : "systems"} matching your filters.
            Passwords stay the same.
          </p>
          <label className="block text-sm">Your Codverts Ops password
            <Input name="current_password" required type="password" autoComplete="current-password"
              maxLength={1024} disabled={checkProgress !== undefined} />
          </label>
          {checkError && <p role="alert" className="text-sm text-red-700">{checkError}</p>}
          {checkProgress !== undefined && <p role="status" className="text-sm text-muted">
            Checked {checkProgress} of {checkTargets.length} systems…
          </p>}
          <Button type="submit" disabled={checkProgress !== undefined}>Check now</Button>
        </form>
      </Modal>}
      {sharedView && supportedAdministrator && detail && <Modal title={detail.name} onClose={() => setDetailsId(undefined)}>
        <div className="space-y-3 text-sm">
          <p className="break-all text-muted">{detail.environment_url || "No system address saved"}</p>
          <div>
            <p className="font-semibold">{readiness(detail)}</p>
            <p className="text-muted">{readinessHelp(detail)}</p>
          </div>
          <dl className="grid grid-cols-2 gap-2 border-t border-line pt-3">
            <dt>{!detail.last_connection_check && detail.last_verified_at ? "Last verified" : "Last connection check"}</dt>
            <dd>{connectionCheckTime(detail)}</dd>
            <dt>Last password change</dt><dd>{detail.shared_admin?.last_password_change ? formatDateTime(detail.shared_admin.last_password_change) : "No recorded change"}</dd>
          </dl>
          {detail.can_check_connection && <Button size="sm" variant="secondary" onClick={() => checkConnection(detail)}>Check now</Button>}
        </div>
      </Modal>}
      {sharedView && reviewKey && <Modal title="Change passwords" onClose={() => { if (!savingReview) setReviewKey(undefined); }}>
        <div className="space-y-4">

          {shared.isFetching && <p role="status" className="text-sm text-muted">Checking readiness…</p>}
          {shared.isError && <p role="alert" className="text-sm">Couldn’t refresh readiness. <Button size="sm" onClick={() => void shared.refetch()}>Retry</Button></p>}
          {selectedRows.length !== selection.size && <p role="alert" className="text-sm">Some selected systems are no longer available. Close this review and update your selection.</p>}
          <div>
            <h3 className="mb-2 text-sm font-semibold">
              Selected systems ({selectedRows.length})
            </h3>
            <div className="max-h-48 overflow-auto">
              <table className="w-full">
                <thead>
                  <tr>
                    <th>System</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {selectedRows.map((row) => (
                    <tr key={row.id}>
                      <td>
                        <p className="font-medium">{row.name}</p>
                        <p className="break-all text-xs text-muted">
                          {row.environment_url}
                        </p>
                      </td>
                      <td>
                        {supportedAdministrator ? (
                          <span className={`inline-flex rounded-sm px-2 py-0.5 text-xs font-medium text-white ${
                            row.shared_admin?.status === "ready"
                              ? "bg-green-700"
                              : "bg-amber-800"
                          }`}>
                            {readiness(row)}
                          </span>
                        ) : (
                          <VerificationBadge status={verification.statusFor(row)} />
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <p className="text-xs text-muted">
            A unique password will be generated for each selected system.
          </p>
          <p className="text-sm">
            Administrator: <strong>{administratorEmail}</strong>
          </p>
          <form className="space-y-3" onSubmit={async (event) => {
            event.preventDefault();
            if (!me || submissionLock.current || savingReview || !reviewKey || !canReview || !effectiveBulkReason || shared.isFetching || shared.isError) return;
            const form = event.currentTarget;
            const values = new FormData(form);
            const password = String(values.get("current_password") ?? "");
            const passwordInput = form.elements.namedItem("current_password");
            if (passwordInput instanceof HTMLInputElement) passwordInput.value = "";
            const operatorId = me.id;
            const generation = submissionGeneration.current;
            submissionLock.current = true;
            setSavingReview(true);
            setReviewError("");
            try {
              const ids = selectedRows.map((row) => row.id);

              beginRecovery({
                key: reviewKey,
                mode: supportedAdministrator
                  ? "shared-bulk"
                  : "alternative-bulk",
                createdAt: new Date().toISOString(),
              });

              const result = supportedAdministrator
                ? await saveBulkRotationRequest(
                    ids, effectiveBulkReason, password, reviewKey,
                  )
                : await saveAlternativeBulkRotation(
                    ids, administratorEmail, effectiveBulkReason, password, reviewKey,
                  );

              finishRecovery(operatorId, reviewKey);
              void cache.invalidateQueries({
                queryKey: ["account-management"],
              });

              if (generation !== submissionGeneration.current) return;

              setReviewKey(undefined);
              setSelection(new Set());
              setNotice(`Password changes queued for ${result.target_count} ${result.target_count === 1 ? "system" : "systems"}.`);
              if (supportedAdministrator) {
                setBulkResults({ id: result.id });
              } else {
                verification.clear();
                setAlternativeResult({ id: result.id, bulk: true });
              }
              void cache.invalidateQueries({ queryKey: ["account-management", "bulk-requests"] });
            } catch (error) {
              const status = isAxiosError(error)
                ? error.response?.status
                : undefined;

              const uncertain = !status
                || ![400, 401, 403, 404, 405, 422, 429].includes(status);

              if (!uncertain) {
                finishRecovery(operatorId, reviewKey);
              }

              if (generation !== submissionGeneration.current) return;

              if (uncertain) {
                setReviewKey(undefined);
                setRotation(undefined);
                setSelection(new Set());
                verification.clear();

                void cache.invalidateQueries({
                  queryKey: ["account-management"],
                });
              } else if (generation === submissionGeneration.current) {
                setReviewError(firstError(error));
                void shared.refetch();
              }
            } finally {
              submissionLock.current = false;
              setSavingReview(false);
              void cache.invalidateQueries({
                queryKey: ["rotation-recovery", operatorId],
              });
            }
          }}>
            <label className="block space-y-1 text-sm">
              <span>Reason for password change</span>
              <Select name="reason" required disabled={savingReview}
                value={bulkReason}
                onChange={(event) => setBulkReason(event.target.value)}>
                <option>Routine password change</option>
                <option>Employee offboarding</option>
                <option>Security precaution</option>
                <option>Credential compromise</option>
                <option>Other</option>
              </Select>
            </label>
            {bulkReason === "Other" && (
              <label className="block space-y-1 text-sm">
                <span>Specify reason</span>
                <Input
                  required
                  maxLength={500}
                  value={bulkCustomReason}
                  disabled={savingReview}
                  onChange={(event) => setBulkCustomReason(event.target.value)}
                />
              </label>
            )}
            <PasswordField
              label="Your Codverts Ops password"
              name="current_password"
              autoComplete="current-password"
              maxLength={1024}
              disabled={savingReview}
            />
            {reviewError && <p role="alert" className="text-sm text-red-700">{reviewError}</p>}
            <div className="flex flex-wrap justify-end gap-2 border-t border-line pt-3">
              <Button type="button" variant="secondary"
                disabled={savingReview}
                onClick={() => setReviewKey(undefined)}>
                Cancel
              </Button>
            <Button type="submit" disabled={savingReview || !effectiveBulkReason || shared.isFetching || shared.isError
              || !canReview}>
              {savingReview ? "Saving…" : "Queue password changes"}
            </Button>
            </div>
          </form>
        </div>
      </Modal>}
      {bulkResults && me && hasAccountAccess && <BulkRotations operatorId={me.id} initialId={bulkResults.id} onClose={() => setBulkResults(undefined)} />}
      {connecting && (checkOnly ? connecting.can_check_connection : inSettings) && <EnrollmentDialog checkOnly={checkOnly} deployment={connecting} onClose={() => setConnecting(undefined)}
        onCheckFailed={() => void cache.invalidateQueries({ queryKey: ["account-management"] })}
        onRevoked={() => {
          setNotice(`${connecting.name} connection revoked.`);
          setConnecting(undefined);
          void cache.invalidateQueries({ queryKey: ["account-management"] });
        }}
        onEnrolled={(result) => {
          const access = result.reset_verified ? "Password-change access verified." : "Account checks only.";
          const count = result.verified_accounts;
          const sharedAccount = result.shared_admin_found === undefined ? ""
            : result.shared_admin_found ? " Shared administrator found." : " Shared administrator not found.";
          setNotice(`${connecting.name} ${checkOnly ? "connection checked" : "connected"}. ${count} ${count === 1 ? "account" : "accounts"} verified.${sharedAccount} ${access}`);
          setConnecting(undefined);
          void cache.invalidateQueries({ queryKey: ["account-management"] });
        }} />}
      {sharedView && !supportedAdministrator && rotation && (
        <Modal title="Change administrator password"
          onClose={() => {
            if (!savingReview) setRotation(undefined);
          }}>
          <form className="space-y-4" onSubmit={async (event) => {
            event.preventDefault();

            if (!me || submissionLock.current || savingReview || !canSubmitAlternative) return;

            const form = event.currentTarget;
            const values = new FormData(form);
            const password = String(values.get("new_password") ?? "");
            const confirmation = String(values.get("confirm_password") ?? "");
            const currentPassword = String(values.get("current_password") ?? "");
            const reason = String(values.get("reason") ?? "").trim();

            if (!password || password !== confirmation) {
              setReviewError("The new passwords must match.");
              return;
            }

            if (!reason || !currentPassword) {
              setReviewError("Enter a reason and your current password.");
              return;
            }

            for (const name of [
              "new_password",
              "confirm_password",
              "current_password",
            ]) {
              const input = form.elements.namedItem(name);
              if (input instanceof HTMLInputElement) input.value = "";
            }

            const operatorId = me.id;
            const generation = submissionGeneration.current;
            submissionLock.current = true;
            setSavingReview(true);
            setReviewError("");

            try {
              beginRecovery({
                key: rotation.key,
                mode: "alternative-individual",
                createdAt: new Date().toISOString(),
              });

              const result = await requestAlternativeRotation(
                rotation.deployment.id,
                administratorEmail,
                password,
                reason,
                currentPassword,
                rotation.key,
              );

              finishRecovery(operatorId, rotation.key);

              void cache.invalidateQueries({
                queryKey: ["account-management"],
              });

              if (generation !== submissionGeneration.current) return;

              setRotation(undefined);
              verification.clear();
              setSelection(new Set());
              setNotice("Administrator password change queued.");
              setAlternativeResult({ id: result.id, bulk: false });

              void cache.invalidateQueries({
                queryKey: ["account-management"],
              });
            } catch (error) {
              const status = isAxiosError(error)
                ? error.response?.status
                : undefined;

              const uncertain = !status
                || ![400, 401, 403, 404, 405, 422, 429].includes(status);

              if (!uncertain) {
                finishRecovery(operatorId, rotation.key);
              }

              if (generation !== submissionGeneration.current) return;

              if (uncertain) {
                setReviewKey(undefined);
                setRotation(undefined);
                setSelection(new Set());
                verification.clear();

                void cache.invalidateQueries({
                  queryKey: ["account-management"],
                });
              } else if (generation === submissionGeneration.current) {
                setReviewError(firstError(error));
                void shared.refetch();
              }
            } finally {
              submissionLock.current = false;
              setSavingReview(false);
              void cache.invalidateQueries({
                queryKey: ["rotation-recovery", operatorId],
              });
            }
          }}>
            <div className="rounded-card border border-line p-3 text-sm">
              <p className="font-semibold">{rotation.deployment.name}</p>
              <p className="break-all text-xs text-muted">
                {rotation.deployment.environment_url}
              </p>
              <p className="mt-2 break-all">{administratorEmail}</p>
            </div>

            {!canSubmitAlternative && (
              <p role="alert" className="text-sm text-amber-800">
                Eligibility could not be confirmed. Close this form and verify the account again.
              </p>
            )}

            <PasswordField
              label="New administrator password"
              name="new_password"
              autoComplete="new-password"
              maxLength={256}
              disabled={savingReview}
            />

            <PasswordField
              label="Confirm new password"
              name="confirm_password"
              autoComplete="new-password"
              maxLength={256}
              disabled={savingReview}
            />

            <label className="block space-y-1 text-sm">
              <span>Reason for password change</span>
              <Input name="reason" required maxLength={500}
                disabled={savingReview}
                placeholder="Enter reason" />
            </label>

            <PasswordField
              label="Your Codverts Ops password"
              name="current_password"
              autoComplete="current-password"
              maxLength={1024}
              disabled={savingReview}
            />

            {reviewError && (
              <p role="alert" className="text-sm text-red-700">
                {reviewError}
              </p>
            )}

            <div className="flex justify-end gap-2 border-t border-line pt-3">
              <Button type="button" variant="secondary"
                disabled={savingReview}
                onClick={() => setRotation(undefined)}>
                Cancel
              </Button>
              <Button type="submit"
                disabled={savingReview || !canSubmitAlternative}>
                {savingReview ? "Saving…" : "Queue password change"}
              </Button>
            </div>
          </form>
        </Modal>
      )}

      {alternativeResult && me && hasAccountAccess && (
        <AlternativeRotationResults
          key={`${me.id}:${alternativeResult.bulk}:${alternativeResult.id}`}
          operatorId={me.id}
          id={alternativeResult.id}
          bulk={alternativeResult.bulk}
          onClose={() => setAlternativeResult(undefined)}
        />
      )}

      {supportedAdministrator && !uncertainSubmission && rotation?.deployment.shared_admin?.account && <ResetDialog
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
