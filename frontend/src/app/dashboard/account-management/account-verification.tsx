"use client";

import { useLayoutEffect, useRef, useState } from "react";
import { isAxiosError } from "axios";
import {
  lookupDeploymentAccount,
  lookupAlternativeAccount,
  type AccountLookupStatus,
  type DeploymentAccess,
} from "@/lib/account-management-api";

export type VerificationStatus =
  | AccountLookupStatus
  | "unchecked"
  | "checking"
  | "permission_required";

export const verificationLabels: Record<VerificationStatus, string> = {
  unchecked: "Not verified",
  checking: "Verifying",
  found: "Account found",
  not_found: "Account not found",
  ambiguous: "Multiple matching accounts",
  protected: "Protected account",
  inactive: "Inactive account",
  not_eligible: "Account not eligible",
  unsupported: "Connector update required",
  not_configured: "Not connected",
  unavailable: "Verification failed",
  permission_required: "No verification permission",
};

export function canVerifyAccount(deployment: DeploymentAccess) {
  return (
    deployment.can_request &&
    deployment.has_saved_connector &&
    !deployment.connection_revoked &&
    !!deployment.installation_id
  );
}

export function connectionKey(deployment: DeploymentAccess) {
  return JSON.stringify([
    deployment.id,
    deployment.environment_url,
    deployment.installation_id,
    deployment.has_saved_connector,
    deployment.connection_revoked,
    deployment.can_request,
    deployment.last_connection_check,
    deployment.connection_check_failed,
  ]);
}

type VerificationEntry = {
  scope: string;
  connection: string;
  status: VerificationStatus;
};

export function useAccountVerification(
  scope: string,
  email: string,
  enabled: boolean,
  alternative = false,
) {
  const [results, setResults] = useState<
    Record<number, VerificationEntry>
  >({});

  const [operation, setOperation] = useState<{
    scope: string;
    total: number;
    completed: number;
  }>();

  const [message, setMessage] = useState<{
    scope: string;
    text: string;
  }>();

  const [previousScope, setPreviousScope] = useState(scope);
  const [previousEnabled, setPreviousEnabled] = useState(enabled);

  if (previousScope !== scope || previousEnabled !== enabled) {
    setPreviousScope(scope);
    setPreviousEnabled(enabled);
    setResults({});
    setOperation(undefined);
    setMessage(undefined);
  }

  const controller = useRef<AbortController | null>(null);

  useLayoutEffect(() => {
    return () => {
      controller.current?.abort();
      controller.current = null;
    };
  }, [scope, enabled, alternative]);

  function clear() {
    controller.current?.abort();
    controller.current = null;
    setResults({});
    setOperation(undefined);
    setMessage(undefined);
  }

  function statusFor(
    deployment: DeploymentAccess,
  ): VerificationStatus {
    if (!deployment.can_request) return "permission_required";

    if (!canVerifyAccount(deployment)) return "not_configured";

    if (!enabled) return "unchecked";

    const entry = results[deployment.id];

    if (
      entry?.scope === scope &&
      entry.connection === connectionKey(deployment)
    ) {
      return entry.status;
    }

    return "unchecked";
  }

  async function verify(targets: DeploymentAccess[]) {
    if (!enabled || controller.current) return;

    const eligible = targets.filter(canVerifyAccount);

    if (!eligible.length) return;

    const request = new AbortController();
    controller.current = request;

    setMessage(undefined);
    setOperation({
      scope,
      total: eligible.length,
      completed: 0,
    });

    function update(
      deployment: DeploymentAccess,
      status: VerificationStatus,
    ) {
      if (request.signal.aborted || controller.current !== request) return;

      setResults((previous) => ({
        ...previous,
        [deployment.id]: {
          scope,
          connection: connectionKey(deployment),
          status,
        },
      }));
    }

    let completed = 0;

    try {
      for (const deployment of eligible) {
        if (request.signal.aborted || controller.current !== request) break;

        update(deployment, "checking");

        try {
          const lookup = alternative
            ? lookupAlternativeAccount
            : lookupDeploymentAccount;

          const result = await lookup(
            deployment.id,
            email,
            request.signal,
          );

          if (request.signal.aborted || controller.current !== request) break;

          if (
            result.deployment_id !== deployment.id ||
            !Object.hasOwn(verificationLabels, result.status) ||
            ["unchecked", "checking", "permission_required"].includes(result.status) ||
            (
              result.status === "found" &&
              (
                result.account?.email !== email ||
                typeof result.account?.id !== "string" ||
                !result.account.id.trim() ||
                result.account.id.length > 255 ||
                /[\u0000-\u001f]/.test(result.account.id)
              )
            )
          ) {
            update(deployment, "unavailable");
          } else {
            update(deployment, result.status);
          }
        } catch (error) {
          if (request.signal.aborted || controller.current !== request) break;

          const code = isAxiosError(error)
            ? error.response?.status
            : undefined;

          if (code === 429 || code === 401 || code === 403) {
            update(deployment, "unchecked");

            setMessage({
              scope,
              text: code === 429
                ? "Lookup limit reached. Try again shortly."
                : "Verification access is unavailable.",
            });

            break;
          }

          update(deployment, "unavailable");
        }

        completed++;

        setOperation({
          scope,
          total: eligible.length,
          completed,
        });
      }
    } finally {
      if (controller.current === request) {
        controller.current = null;
        setOperation(undefined);
      }
    }
  }

  return {
    statusFor,
    verify,
    clear,
    busy: enabled && operation?.scope === scope,
    progress: enabled && operation?.scope === scope
      ? operation
      : undefined,
    message: enabled && message?.scope === scope
      ? message.text
      : undefined,
  };
}

export function VerificationBadge({
  status,
}: {
  status: VerificationStatus;
}) {
  return (
    <span
      role="status"
      className={`inline-flex rounded-sm px-2.5 py-0.5 text-xs font-medium text-white ${
        status === "found"
          ? "bg-green-700"
          : ["unchecked", "not_configured", "permission_required"].includes(status)
            ? "bg-gray-600"
            : status === "checking"
              ? "bg-blue-700"
              : "bg-amber-800"
      }`}
    >
      {verificationLabels[status]}
    </span>
  );
}
