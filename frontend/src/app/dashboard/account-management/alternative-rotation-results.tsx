"use client";

import { useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/modal";
import {
  fetchAlternativeRotation,
  fetchAlternativeBulkRotation,
  checkAlternativeRotation,
  checkAlternativeBulkRotationResult,
  type AlternativeRotationState,
} from "@/lib/account-management-api";
import { firstError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { PasswordField } from "./workspace";

const labels: Record<AlternativeRotationState, string> = {
  queued: "Queued",
  checking: "Checking result",
  password_changed: "Password changed",
  failed: "Password change failed",
  unavailable: "Unavailable",
  needs_review: "Needs review",
};

export function AlternativeRotationResults({
  operatorId,
  id,
  bulk,
  onClose,
}: {
  operatorId: number;
  id: string;
  bulk: boolean;
  onClose: () => void;
}) {
  const cache = useQueryClient();
  const submitting = useRef(false);
  const [checking, setChecking] = useState(false);
  const [checkId, setCheckId] = useState<string>();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const query = useQuery({
    queryKey: [
      "account-management",
      "alternative-result",
      operatorId,
      bulk,
      id,
    ],
    queryFn: async ({ signal }) => {
      if (bulk) {
        return fetchAlternativeBulkRotation(id, signal);
      }

      const result = await fetchAlternativeRotation(id, signal);

      return {
        id: result.id,
        reason: result.reason,
        created_at: result.created_at,
        results: [{
          ...result,
          name: `Deployment #${result.deployment}`,
          origin: "",
        }],
      };
    },
    staleTime: 0,
    refetchInterval: ({ state }) =>
      state.data?.results.some(
        (row) => ["queued", "checking"].includes(row.state),
      ) ? 5000 : false,
  });

  const results = query.isError ? [] : query.data?.results ?? [];

  const successful = results.filter(
    (row) => row.state === "password_changed",
  ).length;

  const pending = results.filter(
    (row) => ["queued", "checking"].includes(row.state),
  ).length;

  const issues = results.length - successful - pending;

  const progress = results.length
    ? Math.round(((results.length - pending) / results.length) * 100)
    : 0;

  async function reconcile(targetId: string, password: string) {
    if (submitting.current || query.isError) return;

    submitting.current = true;
    setChecking(true);
    setError("");
    setNotice("");

    try {
      const result = bulk
        ? await checkAlternativeBulkRotationResult(targetId, password)
        : await checkAlternativeRotation(targetId);

      setNotice(
        result.state === "needs_review"
          ? "The connected system has not confirmed the outcome. Do not submit another password change."
          : `Result confirmed: ${labels[result.state]}.`,
      );

      setCheckId(undefined);
      await query.refetch();

      void cache.invalidateQueries({
        queryKey: ["account-management", "deployments"],
      });
    } catch (failure) {
      setError(firstError(failure));
    } finally {
      submitting.current = false;
      setChecking(false);
    }
  }

  return (
    <Modal
      size="lg"
      title="Password change results"
      onClose={() => {
        if (!submitting.current) onClose();
      }}
    >
      <div className="space-y-4">
        {query.isPending && (
          <p role="status">Loading execution results…</p>
        )}

        {query.isError && (
          <p role="alert" className="text-sm text-red-700">
            Results are unavailable.
            <Button size="sm" variant="secondary"
              onClick={() => void query.refetch()}>
              Refresh
            </Button>
          </p>
        )}

        {!query.isError && query.data && (
          <>
            <div className="text-sm">
              <p className="font-medium">{query.data.reason}</p>
              <p className="text-xs text-muted">
                {formatDateTime(query.data.created_at)}
              </p>
            </div>

            <section className="space-y-3 rounded-card border border-line p-4">
              <div className="flex justify-between text-sm">
                <span className="font-semibold">
                  Execution progress
                </span>
                <span>{progress}%</span>
              </div>

              <div role="progressbar"
                aria-label="Execution progress"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={progress}
                className="h-2 overflow-hidden rounded-full bg-gray-200">
                <div className="h-full rounded-full bg-brand-600"
                  style={{ width: `${progress}%` }} />
              </div>

              <div className="grid grid-cols-3 gap-2">
                <div className="rounded-lg bg-green-50 p-3 text-green-700">
                  <p className="text-xl font-bold">{successful}</p>
                  <p className="text-xs">Successful</p>
                </div>

                <div className="rounded-lg bg-blue-50 p-3 text-blue-700">
                  <p className="text-xl font-bold">{pending}</p>
                  <p className="text-xs">Processing</p>
                </div>

                <div className="rounded-lg bg-amber-50 p-3 text-amber-800">
                  <p className="text-xl font-bold">{issues}</p>
                  <p className="text-xs">With issues</p>
                </div>
              </div>
            </section>

            <div className="flex justify-end">
              <Button size="sm" variant="secondary"
                disabled={query.isFetching || checking}
                onClick={() => void query.refetch()}>
                Refresh results
              </Button>
            </div>

            {notice && <p role="status" className="text-sm">{notice}</p>}

            {error && (
              <p role="alert" className="text-sm text-red-700">
                {error}
              </p>
            )}

            {!results.length && (
              <p className="text-sm text-muted">
                No accessible execution results.
              </p>
            )}

            <ul className="max-h-96 divide-y divide-line overflow-y-auto rounded-card border border-line">
              {results.map((row) => (
                <li key={row.id} className="space-y-2 p-3 text-sm">
                  <p className="font-semibold">{row.name}</p>

                  {row.origin && (
                    <p className="break-all text-xs text-muted">
                      {row.origin}
                    </p>
                  )}

                  <p className="break-all text-xs">{row.email}</p>

                  <Badge tone={
                    row.state === "password_changed" ? "success"
                      : row.state === "failed" ? "danger"
                      : ["needs_review", "unavailable"].includes(row.state)
                        ? "warning" : "info"
                  }>
                    {labels[row.state]}
                  </Badge>

                  {row.completed_at && (
                    <p className="text-xs text-muted">
                      Completed {formatDateTime(row.completed_at)}
                    </p>
                  )}

                  {row.state === "needs_review" && (
                    <div className="space-y-2">
                      <p className="text-xs text-amber-800">
                        The password change outcome is uncertain.
                        Check the existing result before attempting another change.
                      </p>

                      <Button size="sm" variant="secondary"
                        disabled={checking || query.isFetching}
                        onClick={() => {
                          setError("");

                          if (!bulk) {
                            void reconcile(row.id, "");
                            return;
                          }

                          setCheckId(
                            checkId === row.id ? undefined : row.id,
                          );
                        }}>
                        {checkId === row.id ? "Cancel check" : "Check result"}
                      </Button>

                      {bulk && checkId === row.id && (
                        <form className="space-y-2"
                          onSubmit={(event) => {
                            event.preventDefault();

                            if (submitting.current) return;

                            const form = event.currentTarget;
                            const password = String(
                              new FormData(form).get("current_password") ?? "",
                            );

                            form.reset();

                            if (password) {
                              void reconcile(row.id, password);
                            }
                          }}>
                          <PasswordField
                            label="Your Codverts Ops password"
                            name="current_password"
                            autoComplete="current-password"
                            maxLength={1024}
                            disabled={checking}
                          />

                          <Button size="sm" type="submit"
                            disabled={checking || query.isFetching}>
                            {checking ? "Checking…" : "Confirm check"}
                          </Button>
                        </form>
                      )}
                    </div>
                  )}
                </li>
              ))}
            </ul>

            <p className="text-xs text-muted">
              Progress measures processed requests, not the success rate.
              Session invalidation has not been verified.
            </p>
          </>
        )}

        <div className="flex justify-end border-t border-line pt-3">
          <Button variant="secondary" disabled={checking}
            onClick={onClose}>
            Close
          </Button>
        </div>
      </div>
    </Modal>
  );
}
