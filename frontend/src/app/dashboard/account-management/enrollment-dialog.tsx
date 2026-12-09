"use client";

import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { connectManagedDeployment, enrollManagedDeployment, fetchConnectionSummary, issueConnectorInstallerToken, issueManagedConnectionCode, refreshManagedDeployment, revokeManagedDeployment, type DeploymentAccess, type EnrollmentResult } from "@/lib/account-management-api";
import { firstError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

type Mode = "overview" | "connect" | "advanced" | "check" | "disconnect" | "installer";

export function EnrollmentDialog({ deployment, onClose, onEnrolled, onRevoked, onCheckFailed, checkOnly = false }: {
  deployment: DeploymentAccess;
  checkOnly?: boolean;
  onClose: () => void;
  onEnrolled: (result: EnrollmentResult) => void;
  onRevoked: () => void;
  onCheckFailed: () => void;
}) {
  const canManage = !checkOnly && deployment.can_enroll;
  const saved = deployment.has_saved_connector;
  const [mode, setMode] = useState<Mode>(checkOnly ? "check" : saved ? "overview" : "connect");
  const [verifyReset, setVerifyReset] = useState(false);
  const [pending, setPending] = useState<"check" | "save" | "disconnect" | "issue">();
  const [preflight, setPreflight] = useState<EnrollmentResult>();
  const [issued, setIssued] = useState<{ code: string; expires_at: string }>();
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const cache = useQueryClient();
  const summary = useQuery({
    queryKey: ["account-management", "connection-summary", deployment.id],
    queryFn: ({ signal }) => fetchConnectionSummary(deployment.id, signal),
    enabled: canManage && saved,
  });

  function showMode(next: Mode) {
    setError("");
    setPreflight(undefined);
    setVerifyReset(false);
    setIssued(undefined);
    setCopied(false);
    setMode(next);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const button = (event.nativeEvent as SubmitEvent).submitter;
    const save = button instanceof HTMLButtonElement && button.value === "save";
    const issue = mode === "advanced" && button instanceof HTMLButtonElement && button.value === "issue";
    const form = event.currentTarget;
    const fields = new FormData(form);
    const password = String(fields.get("current_password") ?? "");
    const passwordInput = form.elements.namedItem("current_password");
    if (passwordInput instanceof HTMLInputElement) passwordInput.value = "";
    setPending(issue || mode === "installer" ? "issue" : mode === "disconnect" ? "disconnect" : mode === "check" || (mode === "advanced" && !save) ? "check" : "save");
    setError("");
    setNotice("");
    setPreflight(undefined);
    setIssued(undefined);
    setCopied(false);
    try {
      if (mode === "installer" && canManage) {
        const result = await issueConnectorInstallerToken(deployment.id, password, fields.has("allow_password_changes"));
        setIssued({ code: result.token, expires_at: result.expires_at });
        form.reset();
      } else if (mode === "disconnect" && canManage) {
        await revokeManagedDeployment(deployment.id, password);
        onRevoked();
      } else if (mode === "check") {
        const result = await refreshManagedDeployment(deployment.id, password);
        if (checkOnly) onEnrolled(result);
        else {
          showMode("overview");
          setNotice(result.reset_verified ? "Connection and password reset access verified." : "Connection verified. Account checks only.");
          void cache.invalidateQueries({ queryKey: ["account-management"] });
        }
      } else if (mode === "connect" && canManage) {
        onEnrolled(await connectManagedDeployment(deployment.id, String(fields.get("connection_code") ?? "").trim(), password));
      } else if (mode === "advanced" && canManage) {
        if (issue) {
          setIssued(await issueManagedConnectionCode(deployment.id, fields));
          form.reset();
          setVerifyReset(false);
        } else {
          const result = await enrollManagedDeployment(deployment.id, fields, !save);
          if (result.enrolled) onEnrolled(result);
          else setPreflight(result);
        }
      }
    } catch (failure) {
      setError(firstError(failure));
      if (mode === "check") onCheckFailed();
    } finally {
      setPending(undefined);
    }
  }

  const title = { overview: "Connection settings", connect: saved ? "Reconnect system" : "Connect system",
    advanced: "Advanced settings", installer: "Installer token", check: "Check connection", disconnect: "Disconnect system" }[mode];

  return (
    <Modal title={title} onClose={() => { if (!pending) onClose(); }}>
      <div className="space-y-4">
        <div className="rounded-control border border-line p-3 text-sm">
          <p className="font-semibold">{deployment.name}</p>
          <p className="break-all text-muted">{deployment.environment_url}</p>
        </div>
        {mode === "overview" ? <>
          {summary.isPending && <p role="status" className="text-sm text-muted">Loading connection status…</p>}
          {summary.isError && <p role="alert" className="text-sm">
            Couldn’t load connection status. <Button size="sm" variant="ghost" onClick={() => void summary.refetch()}>Retry</Button>
          </p>}
          {summary.data && <dl className="grid grid-cols-[1fr_auto] items-center gap-2 text-sm">
            <dt>Connection status</dt>
            <dd><Badge tone={summary.data.status === "verified" ? "success" : summary.data.status === "disconnected" ? "neutral" : "warning"}>
              {{ verified: "Verified", stale: "Check needed", needs_attention: "Needs attention", disconnected: "Disconnected" }[summary.data.status]}
            </Badge></dd>
            <dt>Password resets</dt>
            <dd>{summary.data.reset_enabled === null ? "Unknown" : !summary.data.reset_enabled ? "Disabled"
              : summary.data.status === "verified" ? "Enabled" : "Verification needed"}</dd>
            <dt>Last verified</dt>
            <dd>{summary.data.last_verified_at ? formatDateTime(summary.data.last_verified_at) : "Never verified"}</dd>
          </dl>}
          {notice && <p role="status" className="text-sm text-green-700">{notice}</p>}
          {canManage && <div className="flex flex-wrap gap-2">
            <Button size="sm" onClick={() => showMode("check")}>Check connection</Button>
            <Button size="sm" variant="secondary" onClick={() => showMode("connect")}>Reconnect</Button>
            <Button size="sm" variant="ghost" onClick={() => showMode("disconnect")}>Disconnect</Button>
          </div>}
        </> : <form key={mode} className="space-y-4" onSubmit={submit} onInput={() => setPreflight(undefined)}>
          {mode === "disconnect" && <p className="text-sm text-muted">
            Disconnecting removes the saved connection from Codverts Ops. Account checks and password changes will stop until you reconnect.
          </p>}
          {saved && (mode === "connect" || mode === "advanced") && <p className="text-sm text-muted">
            The current connection will be replaced after the new connection passes verification.
          </p>}
          {mode === "installer" && <p className="text-sm text-muted">
            Give this single-use token to the installer for this system. It expires after 15 minutes.
          </p>}
          {canManage && mode === "connect" && !saved && !deployment.installation_id && !deployment.connection_revoked && (
            <div className="space-y-3">
              <Button type="button" variant="secondary" className="w-full" disabled={!!pending}
                onClick={() => showMode("installer")}>
                Generate installer token
              </Button>
              <div className="flex items-center gap-3 text-xs text-muted">
                <span className="h-px flex-1 bg-line" />
                <span>Or use a connection code</span>
                <span className="h-px flex-1 bg-line" />
              </div>
            </div>
          )}
          <fieldset disabled={!!pending} className="space-y-3">
            {mode === "installer" && <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" name="allow_password_changes" />
              Allow password reset access
            </label>}
            {mode === "connect" && canManage && <label className="block text-sm">Connection code
              <Input name="connection_code" type="password" required autoComplete="off" maxLength={48}
                aria-describedby="connection-code-help" />
              <span id="connection-code-help" className="mt-1 block text-xs text-muted">
                Paste the single-use code from your technical administrator. It expires after 15 minutes.
              </span>
            </label>}
            {mode === "advanced" && canManage && <>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-sm">Installation ID
                  <Input name="installation" defaultValue={deployment.installation_id ?? ""} required maxLength={80} autoComplete="off" />
                </label>
                <label className="block text-sm">Connector path
                  <Input name="mount" defaultValue="/connect" required maxLength={120} autoComplete="off" />
                </label>
              </div>
              <label className="block text-sm">Discovery key ID
                <Input name="key_id" required maxLength={80} autoComplete="off" />
              </label>
              <label className="block text-sm">Discovery secret
                <Input name="secret" required type="password" pattern="[0-9a-f]{64}" maxLength={64} autoComplete="off"
                  aria-describedby="enrollment-discovery-secret-help" />
                <span id="enrollment-discovery-secret-help" className="mt-1 block text-xs text-muted">
                  Paste the full 64-character secret from the connector setup.
                </span>
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={verifyReset} onChange={(event) => setVerifyReset(event.target.checked)} />
                Enable password resets
              </label>
              <p className="text-xs text-muted">
                Saving replaces the connection credentials. Leave password resets unchecked to save discovery-only access.
              </p>
              {verifyReset && <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-sm">Reset key ID
                  <Input name="reset_key_id" required maxLength={80} autoComplete="off" />
                </label>
                <label className="block text-sm">Reset secret
                  <Input name="reset_secret" required type="password" pattern="[0-9a-f]{64}" maxLength={64} autoComplete="off"
                    aria-describedby="enrollment-reset-secret-help" />
                  <span id="enrollment-reset-secret-help" className="mt-1 block text-xs text-muted">
                    Use the separate 64-character reset secret.
                  </span>
                </label>
              </div>}
            </>}
            <label className="block text-sm">Your Codverts Ops password
              <Input name="current_password" required type="password" autoComplete="current-password" maxLength={1024} />
            </label>
          </fieldset>
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
          {preflight && <p role="status" className="text-sm text-green-700">
            Connection verified. Found {preflight.verified_accounts} accounts.
            {preflight.reset_verified && " Password-reset access verified."}
          </p>}
          {issued && <div className="space-y-2 rounded-control border border-line p-3 text-sm">
            <p role="status">{mode === "installer" ? "Installer token" : "Connection code"} created. Use it for this system by {formatDateTime(issued.expires_at)}.</p>
            <label className="block">Single-use code
              <Input readOnly value={issued.code} onFocus={(event) => event.target.select()} />
            </label>
            <Button size="sm" variant="secondary" onClick={async () => {
              try {
                await navigator.clipboard.writeText(issued.code);
                setCopied(true);
              } catch {
                setError("Couldn’t copy. Select the code and copy it manually.");
              }
            }}>{copied ? "Copied" : "Copy code"}</Button>
          </div>}
          <div className="flex flex-wrap gap-2">
            {mode === "advanced" && <Button type="submit" value="check" variant="secondary" disabled={!!pending}>
              {pending === "check" ? "Checking…" : "Check connection"}
            </Button>}
            {mode === "advanced" && <Button type="submit" value="issue" variant="secondary" disabled={!!pending}>
              {pending === "issue" ? "Generating…" : "Generate connection code"}
            </Button>}
            <Button type="submit" value="save" variant={mode === "disconnect" ? "danger" : "primary"} disabled={!!pending}>
              {pending ? { check: "Checking…", save: "Connecting…", disconnect: "Disconnecting…", issue: "Generating…" }[pending]
                : { connect: saved ? "Confirm reconnect" : "Connect system", advanced: saved ? "Replace connection" : "Save connection",
                    check: checkOnly ? "Check now" : "Check connection", disconnect: "Confirm disconnect", installer: "Generate installer token" }[mode]}
            </Button>
            <Button variant="secondary" disabled={!!pending} onClick={() => {
              if (saved && !checkOnly) showMode("overview");
              else if (mode === "advanced" || mode === "installer") showMode("connect");
              else onClose();
            }}>Cancel</Button>
          </div>
        </form>}
        {canManage && (mode === "connect" || mode === "overview" || mode === "advanced") && (
          <div className="border-t border-line pt-2">
            <Button size="sm" variant="ghost" disabled={!!pending}
              onClick={() => showMode(mode === "advanced" ? saved ? "overview" : "connect" : "advanced")}>
              {mode === "advanced" ? saved ? "Back to connection settings" : "Use a connection code" : "Advanced settings"}
            </Button>
          </div>
        )}
      </div>
    </Modal>
  );
}
