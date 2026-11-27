"use client";

import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  IDENTIFIER_LABELS,
  revealIdentifier,
  type Identifier,
  type MaskedIdentifiers,
} from "@/lib/people-api";

const fields = Object.keys(IDENTIFIER_LABELS) as Identifier[];

export function PrivateIdentifiers({
  id,
  identifiers,
  canReveal,
}: {
  id: string;
  identifiers: MaskedIdentifiers;
  canReveal: boolean;
}) {
  const request = useRef<AbortController | null>(null);
  const [pending, setPending] = useState<Identifier>();
  const [revealed, setRevealed] = useState<{ field: Identifier; value: string }>();
  const [failed, setFailed] = useState<Identifier>();

  useEffect(() => () => request.current?.abort(), []);

  async function show(field: Identifier) {
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setRevealed(undefined);
    setFailed(undefined);
    setPending(field);

    try {
      const value = await revealIdentifier(id, field, controller.signal);
      if (!controller.signal.aborted) setRevealed({ field, value });
    } catch {
      if (!controller.signal.aborted) setFailed(field);
    } finally {
      request.current = null;
      if (!controller.signal.aborted) setPending(undefined);
    }
  }

  return (
    <Card>
      <h2 className="text-base font-semibold text-ink">Bank and ID details</h2>
      {canReveal && <p className="mt-1 text-sm text-muted">The system records each time you reveal a number.</p>}
      <dl className="mt-3 divide-y divide-line">
        {fields.map((field) => {
          const label = IDENTIFIER_LABELS[field];
          const visible = revealed?.field === field;
          return (
            <div key={field} className="flex items-center justify-between gap-3 py-3 last:pb-0">
              <div className="min-w-0">
                <dt className="text-sm text-muted">{label}</dt>
                <dd className="mt-0.5 break-all text-sm text-ink">
                  {visible ? revealed.value : identifiers[field] || "Not on file"}
                </dd>
                {failed === field && (
                  <p role="alert" className="mt-1 text-sm text-red-700">Couldn’t reveal this identifier. Try again.</p>
                )}
              </div>
              {canReveal && identifiers[field] && (
                <Button
                  variant="secondary"
                  size="sm"
                  aria-label={visible ? `Hide ${label}` : `Reveal ${label}`}
                  aria-busy={pending === field}
                  disabled={!!pending}
                  onClick={() => (visible ? setRevealed(undefined) : void show(field))}
                >
                  {visible ? "Hide" : pending === field ? "Revealing…" : "Reveal"}
                </Button>
              )}
            </div>
          );
        })}
      </dl>
    </Card>
  );
}
