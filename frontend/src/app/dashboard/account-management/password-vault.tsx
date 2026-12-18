"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Eye, EyeOff, Copy, Lock, Unlock, RefreshCw,
} from "lucide-react";

import {
  fetchPasswordVault,
  unlockPasswordVault,
  lockPasswordVault,
  revealVaultPassword,
  type PasswordVaultRecord,
} from "@/lib/account-management-api";

import { PasswordField } from "./workspace";

function isSessionValid(expiresAt: string): boolean {
  return Date.parse(expiresAt) > Date.now();
}

const recordKey = (record: PasswordVaultRecord) =>
  `${record.source}:${record.operation_id}`;

const buttonClass =
  "inline-flex items-center justify-center gap-2 rounded-md border px-3 py-2 text-sm font-medium hover:bg-muted disabled:opacity-50";

export function PasswordVault({ operatorId }: { operatorId: number }) {
  const [search, setSearch] = useState("");
  const [session, setSession] = useState<{
    token: string;
    expires_at: string;
  } | null>(null);

  const [revealed, setRevealed] = useState<{
    key: string;
    password: string;
  } | null>(null);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const [remaining, setRemaining] = useState(0);

  const generation = useRef(0);
  const requestPending = useRef(false);

  const hide = useCallback(() => {
    generation.current += 1;
    setRevealed(null);
    setCopied(false);
  }, []);

  const vault = useQuery({
    queryKey: ["account-management", "password-vault", operatorId],
    queryFn: async () => {
      hide();
      return fetchPasswordVault();
    },
    staleTime: 0,
    retry: false,
    refetchOnWindowFocus: true,
  });

  const lock = useCallback(async () => {
    if (requestPending.current) return;

    hide();
    setSession(null);
    setRemaining(0);

    requestPending.current = true;
    setBusy(true);

    try {
      await lockPasswordVault();
    } catch {
      setError("Local vault locked. Server revocation could not be confirmed.");
    } finally {
      requestPending.current = false;
      setBusy(false);
    }
  }, [hide]);

  useEffect(() => {
    if (!session) return;

    const tick = () => {
      const seconds = Math.max(
        0,
        Math.ceil(
          (Date.parse(session.expires_at) - Date.now()) / 1000
        )
      );

      setRemaining(seconds);

      if (!seconds) {
        hide();
        setSession(null);
      }
    };

    tick();
    const timer = window.setInterval(tick, 1000);
    return () => window.clearInterval(timer);
  }, [session, hide]);

  useEffect(() => {
    if (!revealed) return;

    const timer = window.setTimeout(hide, 30000);
    return () => window.clearTimeout(timer);
  }, [revealed, hide]);

  useEffect(() => {
    const onVisibility = () => {
      if (document.hidden) hide();
    };

    window.addEventListener("blur", hide);
    document.addEventListener("visibilitychange", onVisibility);

    return () => {
      generation.current += 1;
      window.removeEventListener("blur", hide);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [hide]);

  const records = (vault.isError ? [] : vault.data?.results ?? [])
    .filter((record) =>
      `${record.name} ${record.administrator} ${record.origin}`
        .toLowerCase()
        .includes(search.trim().toLowerCase())
    );

  const unlocked =
    !!session &&
    remaining > 0 &&
    isSessionValid(session.expires_at);

  async function reveal(record: PasswordVaultRecord) {
    if (
      !session ||
      !unlocked ||
      !isSessionValid(session.expires_at) ||
      requestPending.current ||
      vault.isFetching ||
      vault.isError
    ) return;

    hide();
    setError("");
    requestPending.current = true;
    setBusy(true);

    const currentGeneration = generation.current;

    try {
      const result = await revealVaultPassword(record, session.token);

      if (
        currentGeneration === generation.current &&
        isSessionValid(session.expires_at) &&
        !document.hidden &&
        document.hasFocus()
      ) {
        setRevealed({
          key: recordKey(record),
          password: result.password,
        });
      }
    } catch {
      if (currentGeneration === generation.current) {
        setError("Unable to retrieve password. Unlock again or refresh the vault.");
        setSession(null);
        hide();
      }
    } finally {
      requestPending.current = false;
      setBusy(false);
    }
  }

  return (
    <section aria-label="Password vault" className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold">Password vault</h2>
          <p className="text-sm text-muted-foreground">
            Credentials from confirmed password changes.
            External password changes may not be reflected.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <span className="rounded-full border px-3 py-1 text-xs font-medium">
            {unlocked
              ? `Unlocked · ${Math.floor(remaining / 60)}:${String(remaining % 60).padStart(2, "0")}`
              : "Locked"}
          </span>

          {unlocked && (
            <button
              type="button"
              className={buttonClass}
              disabled={busy}
              onClick={() => void lock()}
            >
              <Lock className="h-4 w-4" />
              Lock vault
            </button>
          )}
        </div>
      </div>

      {!unlocked && (
        <form
          className="rounded-lg border bg-background p-4"
          onSubmit={async (event) => {
            event.preventDefault();

            if (requestPending.current) return;

            const form = event.currentTarget;
            const password = String(
              new FormData(form).get("current_password") ?? ""
            );

            if (!password) return;

            form.reset();
            requestPending.current = true;
            setBusy(true);
            setError("");

            const currentGeneration = generation.current;

            try {
              const result = await unlockPasswordVault(password);

              if (currentGeneration === generation.current) {
                setSession(result);
              }
            } catch {
              setError("Unable to unlock the vault. Check your Ops password.");
            } finally {
              requestPending.current = false;
              setBusy(false);
            }
          }}
        >
          <div className="mb-3 flex items-center gap-2 font-medium">
            <Lock className="h-4 w-4" />
            Unlock password vault
          </div>

          <p className="mb-4 text-sm text-muted-foreground">
            Confirm your Ops password once to reveal credentials for five minutes.
            All password retrievals are audited.
          </p>

          <div className="flex flex-wrap items-end gap-3">
            <div className="w-full max-w-sm">
              <PasswordField
                label="Current password"
                name="current_password"
                autoComplete="current-password"
                maxLength={1024}
                disabled={busy}
              />
            </div>

            <button
              type="submit"
              disabled={busy}
              className="inline-flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-50"
            >
              <Unlock className="h-4 w-4" />
              {busy ? "Verifying..." : "Unlock vault"}
            </button>
          </div>
        </form>
      )}

      {error && (
        <p role="alert" className="rounded-md border p-3 text-sm text-red-600">
          {error}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <input
          type="search"
          aria-label="Search password vault"
          placeholder="Search systems or administrators..."
          value={search}
          onChange={(event) => {
            hide();
            setSearch(event.target.value);
          }}
          className="w-full max-w-sm rounded-md border bg-background px-3 py-2 text-sm"
        />

        <button
          type="button"
          className={buttonClass}
          disabled={vault.isFetching}
          onClick={() => {
            hide();
            void vault.refetch();
          }}
        >
          <RefreshCw className="h-4 w-4" />
          Refresh
        </button>
      </div>

      {vault.isPending ? (
        <p>Loading password vault...</p>
      ) : vault.isError ? (
        <p role="alert">Password vault is unavailable or access is restricted.</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border bg-background">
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
                  <th key={label} className="whitespace-nowrap px-4 py-3 font-medium">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>

            <tbody>
              {records.map((record) => {
                const visible =
                  unlocked &&
                  !vault.isFetching &&
                  revealed?.key === recordKey(record);

                return (
                  <tr key={recordKey(record)} className="border-b last:border-b-0">
                    <td className="px-4 py-3 font-medium">{record.name}</td>
                    <td className="px-4 py-3">{record.administrator}</td>
                    <td className="px-4 py-3">{record.origin}</td>
                    <td className="whitespace-nowrap px-4 py-3">
                      {new Date(record.changed_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 font-mono">
                      {visible ? revealed?.password : "••••••••"}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          className={buttonClass}
                          disabled={!unlocked || busy || vault.isFetching}
                          onClick={() => visible ? hide() : void reveal(record)}
                        >
                          {visible ? (
                            <EyeOff className="h-4 w-4" />
                          ) : (
                            <Eye className="h-4 w-4" />
                          )}
                          {visible ? "Hide" : "Reveal"}
                        </button>

                        {visible && (
                          <button
                            type="button"
                            className={buttonClass}
                            onClick={async () => {
                              if (
                                !session ||
                                !isSessionValid(session.expires_at) ||
                                !revealed ||
                                document.hidden ||
                                !document.hasFocus() ||
                                vault.isFetching ||
                                vault.isError
                              ) {
                                hide();
                                return;
                              }

                              const currentGeneration = generation.current;

                              try {
                                await navigator.clipboard.writeText(
                                  revealed.password
                                );

                                if (
                                  currentGeneration === generation.current
                                ) {
                                  setCopied(true);
                                }
                              } catch {
                                setError("Unable to copy password.");
                              }
                            }}
                          >
                            <Copy className="h-4 w-4" />
                            {copied ? "Copied" : "Copy"}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}

              {!records.length && (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-muted-foreground">
                    No available password records found.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
