"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import {
  fetchPasswordVault,
  revealVaultPassword,
  type PasswordVaultRecord,
} from "@/lib/account-management-api";

import { PasswordField } from "./workspace";

export function PasswordVault({
  operatorId,
}: {
  operatorId: number;
}) {
  const [search, setSearch] = useState("");
  const [selected, setSelected] =
    useState<PasswordVaultRecord | null>(null);

  const vault = useQuery({
    queryKey: ["account-management", "password-vault", operatorId],
    queryFn: fetchPasswordVault,
    staleTime: 0,
    retry: false,
    refetchOnWindowFocus: true,
  });

  const records = (vault.isError ? [] : vault.data?.results ?? [])
    .filter((record) =>
      `${record.name} ${record.administrator} ${record.origin}`
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
    );

  return (
    <section aria-label="Password vault" className="space-y-4">
      <div>
        <h2 className="text-xl font-semibold">Password vault</h2>
        <p className="text-sm text-muted-foreground">
          Retrieve credentials from confirmed password changes.
          Passwords changed outside Codverts Ops may differ.
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <input
          type="search"
          aria-label="Search password vault"
          placeholder="Search systems or administrators..."
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          className="w-full max-w-sm rounded-md border bg-background px-3 py-2 text-sm"
        />

        <button
          type="button"
          onClick={() => void vault.refetch()}
          disabled={vault.isFetching}
          className="rounded-md border px-4 py-2 text-sm"
        >
          Refresh
        </button>
      </div>

      {vault.isPending ? (
        <p>Loading password vault...</p>
      ) : vault.isError ? (
        <p role="alert">
          Password vault is unavailable or access is restricted.
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full text-left text-sm">
            <thead className="border-b bg-muted/50">
              <tr>
                {[
                  "System",
                  "Administrator",
                  "Website",
                  "Recorded change",
                  "Password",
                  "Action",
                ].map((label) => (
                  <th key={label} className="px-4 py-3 font-medium">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>

            <tbody>
              {records.map((record) => (
                <tr
                  key={`${record.source}:${record.operation_id}`}
                  className="border-b last:border-b-0"
                >
                  <td className="px-4 py-3 font-medium">
                    {record.name}
                  </td>
                  <td className="px-4 py-3">
                    {record.administrator}
                  </td>
                  <td className="px-4 py-3">
                    {record.origin}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3">
                    {new Date(record.changed_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-3">••••••••</td>
                  <td className="px-4 py-3">
                    <button
                      type="button"
                      disabled={vault.isFetching}
                      onClick={() => setSelected(record)}
                      className="rounded-md border px-3 py-1.5 font-medium"
                    >
                      Reveal
                    </button>
                  </td>
                </tr>
              ))}

              {!records.length && (
                <tr>
                  <td
                    colSpan={6}
                    className="px-4 py-10 text-center text-muted-foreground"
                  >
                    No available password records found.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {selected && !vault.isError &&
        !vault.isFetching &&
        vault.data?.results.some(
          (record) =>
            record.source === selected.source &&
            record.operation_id === selected.operation_id,
        ) && (
        <RevealPassword
          key={`${operatorId}:${selected.source}:${selected.operation_id}`}
          record={selected}
          onClose={() => setSelected(null)}
        />
      )}
    </section>
  );
}

function RevealPassword({
  record,
  onClose,
}: {
  record: PasswordVaultRecord;
  onClose: () => void;
}) {
  const lock = useRef(false);
  const [busy, setBusy] = useState(false);
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  const generation = useRef(0);

  useEffect(() => {
    function hideCredentials() {
      generation.current += 1;
      setPassword("");
      setCopied(false);
    }

    function handleVisibility() {
      if (document.hidden) hideCredentials();
    }

    window.addEventListener("blur", hideCredentials);
    document.addEventListener("visibilitychange", handleVisibility);

    return () => {
      generation.current += 1;
      window.removeEventListener("blur", hideCredentials);
      document.removeEventListener("visibilitychange", handleVisibility);
    };
  }, []);

  useEffect(() => {
    if (!password) return;

    const timer = window.setTimeout(() => {
      setPassword("");
      setCopied(false);
    }, 30000);

    return () => window.clearTimeout(timer);
  }, [password]);


  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <section
        role="dialog"
        aria-modal="true"
        aria-label="Reveal administrator password"
        className="w-full max-w-md space-y-4 rounded-xl border bg-background p-6 shadow-lg"
      >
        <h3 className="text-lg font-semibold">
          Reveal administrator password
        </h3>

        <div className="rounded-md border p-3 text-sm">
          <p className="font-medium">{record.name}</p>
          <p>{record.administrator}</p>
          <p className="break-all text-muted-foreground">
            {record.origin}
          </p>
        </div>

        {password ? (
          <div className="space-y-3">
            <div className="break-all rounded-md border bg-muted p-3 font-mono text-sm">
              {password}
            </div>

            <button
              type="button"
              className="rounded-md border px-3 py-2 text-sm"
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(password);
                  setCopied(true);
                } catch {
                  setError("Unable to copy the password.");
                }
              }}
            >
              {copied ? "Copied" : "Copy password"}
            </button>

            <button
              type="button"
              className="ml-2 rounded-md border px-3 py-2 text-sm"
              onClick={() => {
                setPassword("");
                setCopied(false);
                setError("");
              }}
            >
              Hide password
            </button>
          </div>
        ) : (
          <form
            className="space-y-4"
            onSubmit={async (event) => {
              event.preventDefault();

              if (lock.current) return;

              const form = event.currentTarget;
              const currentPassword = String(
                new FormData(form).get("current_password") ?? "",
              );

              if (!currentPassword) return;

              form.reset();
              lock.current = true;
              const requestGeneration = generation.current;
              setBusy(true);
              setError("");

              try {
                const result = await revealVaultPassword(
                  record,
                  currentPassword,
                );

                if (
                  requestGeneration === generation.current &&
                  !document.hidden &&
                  document.hasFocus()
                ) {
                  setPassword(result.password);
                }
              } catch {
                setError(
                  "Unable to reveal the password. Check your credentials or refresh the vault.",
                );
              } finally {
                lock.current = false;
                setBusy(false);
              }
            }}
          >
            <p className="text-sm text-muted-foreground">
              Confirm your Codverts Ops password.
              Credential retrieval is recorded in the audit log.
            </p>

            <PasswordField
              label="Current password"
              name="current_password"
              autoComplete="current-password"
              maxLength={1024}
              disabled={busy}
            />

            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground"
            >
              {busy ? "Verifying..." : "Reveal password"}
            </button>
          </form>
        )}

        {error && (
          <p role="alert" className="text-sm text-red-600">
            {error}
          </p>
        )}

        <button
          type="button"
          disabled={busy}
          onClick={() => {
            setPassword("");
            onClose();
          }}
          className="w-full rounded-md border px-4 py-2 text-sm"
        >
          Close
        </button>
      </section>
    </div>
  );
}
