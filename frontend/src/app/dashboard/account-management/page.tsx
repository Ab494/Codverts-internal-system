"use client";

import { useDeferredValue, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Settings } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/field";
import { PageHeader } from "@/components/ui/page-header";
import { Pagination } from "@/components/ui/pagination";
import { StatusBadge } from "@/components/ui/status-badge";
import { fetchManagedDeployments, fetchOperatorAccess, fetchVerificationOverview, operatorAccessKey, type DeploymentAccess } from "@/lib/account-management-api";
import { fetchMe } from "@/lib/auth";
import { formatDateTime } from "@/lib/format";

import { DeploymentWorkspace, ResetDialog } from "./workspace";
import { EnrollmentDialog } from "./enrollment-dialog";
import { ResetHistory } from "./reset-history";

export default function AccountManagementPage() {
  const { data: me, isError: sessionError } = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const access = useQuery({
    queryKey: operatorAccessKey(me?.id),
    queryFn: ({ signal }) => fetchOperatorAccess(signal),
    enabled: !!me,
  });
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<DeploymentAccess>();
  const [rotation, setRotation] = useState<{ deployment: DeploymentAccess; key: string }>();
  const [connecting, setConnecting] = useState<DeploymentAccess>();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [view, setView] = useState<"shared" | "all" | "history">("shared");
  const [notice, setNotice] = useState("");
  const cache = useQueryClient();
  const query = useDeferredValue(search.trim());
  const inSettings = settingsOpen && !!access.data?.can_manage_connectors;
  const sharedView = !inSettings && view === "shared";
  const showHistory = !inSettings && view === "history";
  const deployments = useQuery({
    queryKey: ["account-management", "deployments", me?.id, page, query, sharedView],
    queryFn: ({ signal }) => fetchManagedDeployments(page, query, signal, sharedView),
    enabled: !!access.data?.has_access && !selected && !showHistory,
    refetchInterval: sharedView ? 15000 : false,
  });

  const overview = useQuery({
    queryKey: ["account-management", "overview", me?.id],
    queryFn: ({ signal }) => fetchVerificationOverview(signal),
    enabled: !!access.data?.has_access && !selected && !sharedView && !showHistory,
  });

  function showSettings(open: boolean) {
    setSettingsOpen(open);
    setSearch("");
    setPage(1);
    setNotice("");
  }

  return (
    <div className="min-w-0 space-y-4">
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
          {!inSettings && <nav aria-label="Account Management views" className="flex gap-2">
            <Button size="sm" variant={sharedView ? "primary" : "secondary"} aria-current={sharedView ? "page" : undefined}
              onClick={() => { setView("shared"); setPage(1); }}>Shared super-admin</Button>
            <Button size="sm" variant={view === "all" ? "primary" : "secondary"} aria-current={view === "all" ? "page" : undefined}
              onClick={() => { setView("all"); setPage(1); }}>All deployments</Button>
            <Button size="sm" variant={showHistory ? "primary" : "secondary"} aria-current={showHistory ? "page" : undefined}
              onClick={() => { setView("history"); setNotice(""); }}>History</Button>
          </nav>}
          {showHistory && me ? <ResetHistory operatorId={me.id} canManageConnectors={!!access.data?.can_manage_connectors} /> : <>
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
              className="max-w-xs" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
          </div>
          {deployments.isPending && <p role="status">Loading deployments…</p>}
          {deployments.isError && <p role="alert">Couldn’t load deployments. <Button size="sm" onClick={() => void deployments.refetch()}>Retry</Button></p>}
          {deployments.data && (
            <>
              <div className="overflow-x-auto rounded-card border border-line" role="region" aria-label="Deployments" tabIndex={0}>
                <table className="w-full min-w-[700px] text-left text-sm">
                  <thead className="bg-gray-100 text-xs"><tr>
                    {["System / client", "Environment", sharedView ? "Reset readiness" : "Discovery",
                      sharedView ? "Last password change" : "Last verified", "Action"].map((column) => <th key={column} scope="col" className="p-3">{column}</th>)}
                  </tr></thead>
                  <tbody className="divide-y divide-line">
                    {deployments.data.results.map((deployment) => <tr key={deployment.id}>
                      <td className="p-3"><p className="font-semibold">{deployment.name}</p><p className="text-xs text-muted">{deployment.client}</p></td>
                      <td className="max-w-52 break-all p-3">{deployment.environment_url || "Unconfigured"}</td>
                      <td className="p-3"><StatusBadge status={sharedView ? deployment.shared_admin?.status ?? "unverified" : deployment.verification} /></td>
                      <td className="whitespace-nowrap p-3">
                        {sharedView ? formatDateTime(deployment.shared_admin?.last_password_change) : formatDateTime(deployment.last_verified_at)}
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
                    {deployments.data.results.length === 0 && <tr><td colSpan={5} className="p-4 text-center text-muted">No deployments match your search.</td></tr>}
                  </tbody>
                </table>
              </div>
              <Pagination page={page} count={deployments.data.count} hasPrevious={!!deployments.data.previous}
                hasNext={!!deployments.data.next} noun="deployments" onPageChange={setPage} />
            </>
          )}
        </Card>
          </>}
        </>
      ))}
      {inSettings && connecting && <EnrollmentDialog deployment={connecting} onClose={() => setConnecting(undefined)}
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
