"use client";

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { enrollManagedDeployment, refreshManagedDeployment, revokeManagedDeployment, type DeploymentAccess, type EnrollmentResult } from "@/lib/account-management-api";
import { firstError } from "@/lib/errors";

export function EnrollmentDialog({ deployment, onClose, onEnrolled, onRevoked }: {
  deployment: DeploymentAccess;
  onClose: () => void;
  onEnrolled: (result: EnrollmentResult) => void;
  onRevoked: () => void;
}) {
  const [editCredentials, setEditCredentials] = useState(!deployment.has_saved_connector);
  const [revoking, setRevoking] = useState(false);
  const [verifyReset, setVerifyReset] = useState(false);
  const [pending, setPending] = useState<"check" | "save" | "revoke">();
  const [preflight, setPreflight] = useState<EnrollmentResult>();
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const button = (event.nativeEvent as SubmitEvent).submitter;
    const save = button instanceof HTMLButtonElement && button.value === "save";
    const fields = new FormData(event.currentTarget);
    setPending(revoking ? "revoke" : save || !editCredentials ? "save" : "check");
    setError("");
    setPreflight(undefined);
    try {
      if (revoking) {
        await revokeManagedDeployment(deployment.id, String(fields.get("current_password") ?? ""));
        onRevoked();
        return;
      }
      const result = editCredentials
        ? await enrollManagedDeployment(deployment.id, fields, !save)
        : await refreshManagedDeployment(deployment.id, String(fields.get("current_password") ?? ""));
      if (result.enrolled) onEnrolled(result);
      else setPreflight(result);
    } catch (failure) {
      setError(firstError(failure));
    } finally {
      setPending(undefined);
    }
  }

  return (
    <Modal title={deployment.installation_id ? "Connection settings" : "Connect system"} onClose={() => { if (!pending) onClose(); }}>
      <form className="space-y-4" onSubmit={submit} onInput={() => setPreflight(undefined)}>
        <div className="rounded-control border border-line p-3 text-sm">
          <p className="font-semibold">{deployment.name}</p>
          <p className="break-all text-muted">{deployment.environment_url}</p>
        </div>
        {revoking && <p className="text-sm text-muted">
          This removes the saved keys from Codverts Ops and stops future account refreshes and password changes
          through this connection. Reconnect the deployment with valid keys to resume.
        </p>}
        <fieldset disabled={!!pending} className="space-y-3">
          {editCredentials && <>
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
        <div className="flex flex-wrap gap-2">
          {revoking ? <>
            <Button type="submit" disabled={!!pending}>{pending ? "Revoking…" : "Confirm revocation"}</Button>
            <Button type="button" variant="secondary" disabled={!!pending} onClick={() => {
              setRevoking(false); setError("");
            }}>Cancel</Button>
          </> : editCredentials ? <>
            <Button type="submit" value="check" variant="secondary" disabled={!!pending}>
              {pending === "check" ? "Checking…" : "Check connection"}
            </Button>
            <Button type="submit" value="save" disabled={!!pending}>
              {pending === "save" ? "Connecting…" : "Save connection"}
            </Button>
          </> : <>
            <Button type="submit" disabled={!!pending}>
              {pending ? "Refreshing…" : "Refresh accounts"}
            </Button>
            <Button type="button" variant="secondary" disabled={!!pending} onClick={() => {
              setError("");
              setEditCredentials(true);
            }}>Replace credentials</Button>
            <Button type="button" variant="secondary" disabled={!!pending} onClick={() => {
              setError(""); setRevoking(true);
            }}>Revoke connection</Button>
          </>}
        </div>
      </form>
    </Modal>
  );
}
