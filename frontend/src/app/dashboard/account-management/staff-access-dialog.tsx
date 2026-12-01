"use client";

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { changeStaffAccess, type ManagedAccount } from "@/lib/account-management-api";
import { firstError } from "@/lib/errors";

export function StaffAccessDialog({ account, deployment, onClose, onComplete }: {
  account: ManagedAccount;
  deployment: number;
  onClose: () => void;
  onComplete: (message: string) => void;
}) {
  const [operationId] = useState(() => crypto.randomUUID());
  const [checking, setChecking] = useState(account.pending_access_enabled != null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const enabled = account.pending_access_enabled ?? !account.enabled;
  const title = enabled ? "Restore access" : "Suspend access";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    form.reset();
    setBusy(true);
    setError("");
    try {
      const result = await changeStaffAccess(deployment, account.id, operationId, enabled,
        String(fields.get("reason") ?? ""), String(fields.get("password") ?? ""));
      if (result.outcome === "pending") {
        setChecking(true);
        return;
      }
      if (result.outcome === "access_suspended" || result.outcome === "access_restored") {
        onComplete(enabled ? "Staff access restored." : "Staff access suspended.");
      } else {
        setError("The connected system declined the access change.");
      }
    } catch (failure) {
      setError(firstError(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title={checking ? "Check staff access change" : title} onClose={() => { if (!busy) onClose(); }}>
      <form className="space-y-3" onSubmit={submit}>
        <p className="font-semibold">{account.display_name}</p>
        {checking ? <p role="status" className="text-sm text-muted">Waiting for confirmation from the connected system.</p> : <>
          <p className="text-sm text-muted">{enabled ? "The account will be able to sign in again." : "The account will be signed out and unable to sign in."}</p>
          <label className="block text-sm">Reason
            <Textarea name="reason" required maxLength={500} disabled={busy} />
          </label>
        </>}
        <label className="block text-sm">Your Codverts Ops password
          <Input name="password" type="password" required maxLength={1024} autoComplete="current-password" disabled={busy} />
        </label>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <Button type="submit" disabled={busy}>{busy ? "Checking…" : checking ? "Check status" : title}</Button>
      </form>
    </Modal>
  );
}
