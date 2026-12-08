"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { Pagination } from "@/components/ui/pagination";
import { checkBulkRotationResult, fetchBulkRotation, fetchBulkRotations, revealBulkPassword, retryBulkRotationResult } from "@/lib/account-management-api";
import { downloadCsv } from "@/lib/export";
import { deploymentEnvironments } from "@/lib/systems-api";
import { firstError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

const labels: Record<string, string> = {
  queued: "Queued",
  checking: "Checking result",
  password_changed: "Password changed",
  failed: "Password change failed",
  unavailable: "Unavailable",
  needs_review: "Needs review",
};

const resultActions: Record<string, [string, string]> = {
  password_changed: ["Retrieve password", "Hide password"],
  needs_review: ["Check result", "Cancel check"],
  failed: ["Retry password change", "Cancel retry"],
  unavailable: ["Retry password change", "Cancel retry"],
};

function spreadsheetText(value: string) {
  return /^[\s\uFEFF]*[=+@-]|^[\t\r\n]/u.test(value) ? "'" + value : value;
}

export function BulkRotations({ operatorId, initialId, onClose }: {
  operatorId: number;
  initialId?: string;
  onClose: () => void;
}) {
  const cache = useQueryClient();
  const [checkMessage, setCheckMessage] = useState("");
  const [id, setId] = useState(initialId);
  const [page, setPage] = useState(1);
  const [revealId, setRevealId] = useState<string>();
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [revealing, setRevealing] = useState(false);
  const list = useQuery({
    queryKey: ["account-management", "bulk-requests", operatorId, page],
    queryFn: ({ signal }) => fetchBulkRotations(page, signal),
    enabled: !id,
    staleTime: 0,
  });
  const detail = useQuery({
    queryKey: ["account-management", "bulk-request", operatorId, id],
    queryFn: ({ signal }) => fetchBulkRotation(id!, signal),
    enabled: !!id,
    refetchInterval: ({ state }) => state.data?.results.some((row) => ["queued", "checking"].includes(row.state)) ? 3000 : false,
  });
  const query = id ? detail : list;
  const results = detail.data?.results ?? [];
  const changed = results.filter((row) => row.state === "password_changed").length;
  const pending = results.filter((row) => ["queued", "checking"].includes(row.state)).length;

  return <Modal size="lg" title={id ? "Password change results" : "Password change history"} onClose={() => { if (!revealing) onClose(); }}>
    <div className="space-y-3">
      {query.isPending && <p role="status">Loading…</p>}
      {query.isError && <p role="alert">Couldn’t load rotations. <Button size="sm" onClick={() => void query.refetch()}>Retry</Button></p>}
      {!id && list.data && <>
        {!list.data.results.length && <p>No bulk rotation requests yet.</p>}
        <ul className="divide-y divide-line">
          {list.data.results.map((row) => <li key={row.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <div><p>{row.reason}</p><p className="text-xs text-muted">{formatDateTime(row.created_at)}</p></div>
            <Button size="sm" variant="secondary" onClick={() => setId(row.id)}>View results</Button>
          </li>)}
        </ul>
        <Pagination page={page} count={list.data.count} hasNext={!!list.data.next} hasPrevious={!!list.data.previous}
          noun="requests" onPageChange={setPage} />
      </>}
      {id && detail.data && <>
        <Button size="sm" variant="secondary" disabled={revealing} onClick={() => {
          setId(undefined); setRevealId(undefined); setPassword(""); setError(""); setCheckMessage("");
        }}>Back to requests</Button>
        <p>{detail.data.reason}</p>
        <p className="text-sm text-muted">{detail.data.operator} · {formatDateTime(detail.data.created_at)}</p>
        {!!results.length && <Button size="sm" variant="secondary" onClick={() => {
          const operation = detail.data;
          if (!operation) return;
          downloadCsv(`rotation-${operation.id}`, [
            { header: "Request", value: () => operation.id },
            { header: "Operator", value: () => spreadsheetText(operation.operator) },
            { header: "Reason", value: () => spreadsheetText(operation.reason) },
            { header: "Requested (UTC)", value: () => operation.created_at },
            { header: "Deployment", value: (row) => spreadsheetText(row.name) },
            { header: "Environment", value: (row) => deploymentEnvironments[row.environment] },
            { header: "Address", value: (row) => spreadsheetText(row.origin) },
            { header: "Outcome", value: (row) => labels[row.state] ?? row.state },
            { header: "Result recorded (UTC)", value: (row) => row.completed_at ?? "" },
            { header: "Session invalidation", value: (row) => row.session_verification === "not_measured" ? "Not measured by this rotation" : "" },
          ], results);
        }}>Download report</Button>}
        <section className="space-y-4 rounded-xl border border-line bg-gray-50 p-4">
          <div className="flex items-center justify-between">
            <p className="text-sm font-semibold">Execution progress</p>
            <span className="text-sm font-semibold tabular-nums">
              {results.length ? Math.round(((results.length - pending) / results.length) * 100) : 0}%
            </span>
          </div>

          <div
            role="progressbar"
            aria-label="Password change processing progress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={results.length ? Math.round(((results.length - pending) / results.length) * 100) : 0}
            className="h-2 overflow-hidden rounded-full bg-gray-200"
          >
            <div
              className="h-full rounded-full bg-brand-600 transition-all duration-300"
              style={{
                width: `${results.length ? ((results.length - pending) / results.length) * 100 : 0}%`,
              }}
            />
          </div>

          <div className="grid grid-cols-3 gap-2" aria-live="polite">
            <div className="rounded-lg border border-green-100 bg-green-50 p-3">
              <p className="text-xl font-bold text-green-700">{changed}</p>
              <p className="text-xs text-green-700">Successful</p>
            </div>
            <div className="rounded-lg border border-blue-100 bg-blue-50 p-3">
              <p className="text-xl font-bold text-blue-700">{pending}</p>
              <p className="text-xs text-blue-700">Processing</p>
            </div>
            <div className="rounded-lg border border-amber-100 bg-amber-50 p-3">
              <p className="text-xl font-bold text-amber-800">
                {results.length - changed - pending}
              </p>
              <p className="text-xs text-amber-800">With issues</p>
            </div>
          </div>
        </section>
        {checkMessage && <p role="status" className="text-sm">{checkMessage}</p>}
        {!results.length && <p className="text-sm">No execution results are available for this request.</p>}
        <ul className="max-h-96 divide-y divide-line overflow-y-auto rounded-xl border border-line">
          {results.map((row) => <li key={row.id} className="space-y-2 p-4 text-sm transition-colors hover:bg-gray-50">
            <p className="font-medium">{row.name}</p>
            <p className="break-all text-xs text-muted">{deploymentEnvironments[row.environment]} · {row.origin}</p>
            {row.session_verification === "not_measured" && <p className="text-xs text-muted">Session sign-out was not measured by this rotation.</p>}
            {row.completed_at && <p className="text-xs text-muted">{formatDateTime(row.completed_at)}</p>}
            <Badge tone={
              row.state === "password_changed" ? "success"
                : row.state === "failed" ? "danger"
                : ["needs_review", "unavailable"].includes(row.state) ? "warning"
                : "info"
            }>{labels[row.state] ?? row.state}</Badge>
            {resultActions[row.state] && <Button size="sm" variant="secondary" className="ml-2" disabled={revealing} onClick={() => {
              setRevealId(revealId === row.id ? undefined : row.id); setPassword(""); setError(""); setCheckMessage("");
            }}>{resultActions[row.state][revealId === row.id ? 1 : 0]}</Button>}
            {revealId === row.id && resultActions[row.state] && (password ? <p className="break-all rounded border border-line p-2 font-mono">{password}</p> :
              <form className="space-y-2" onSubmit={async (event) => {
                event.preventDefault();
                if (revealing) return;
                const form = event.currentTarget;
                const value = String(new FormData(form).get("current_password") ?? "");
                form.reset();
                setRevealing(true);
                setError("");
                try {
                  if (row.state === "needs_review") {
                    const result = await checkBulkRotationResult(row.id, value);
                    setCheckMessage(result.state === "needs_review"
                      ? "The deployment still hasn’t confirmed this change. The request remains marked Needs review."
                      : `Result confirmed: ${labels[result.state] ?? result.state}.`);
                    setRevealId(undefined);
                    await detail.refetch();
                    void cache.invalidateQueries({ queryKey: ["account-management", "deployments"] });
                  } else if (row.state === "failed" || row.state === "unavailable") {
                    const retry = await retryBulkRotationResult(row.id, value);
                    setRevealId(undefined);
                    setId(retry.id);
                    setCheckMessage("A new password change was queued.");
                    void cache.invalidateQueries({ queryKey: ["account-management", "bulk-requests"] });
                  } else {
                    setPassword(await revealBulkPassword(row.id, value));
                  }
                } catch (failure) {
                  setError(firstError(failure));
                } finally {
                  setRevealing(false);
                }
              }}>
                <label className="block">Your Codverts Ops password
                  <Input name="current_password" type="password" autoComplete="current-password" required maxLength={1024} />
                </label>
                {error && <p role="alert">{error}</p>}
                <Button size="sm" type="submit" disabled={revealing}>{row.state === "password_changed" ? "Reveal password" : row.state === "needs_review" ? "Check result" : "Queue retry"}</Button>
              </form>)}
          </li>)}
        </ul>
      </>}
    </div>
  </Modal>;
}
