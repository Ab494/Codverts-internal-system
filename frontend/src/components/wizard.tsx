"use client";

import { useEffect, useRef, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

export function Wizard({
  steps,
  step,
  busy,
  error,
  submitLabel,
  onBack,
  onSubmit,
  children,
}: {
  steps: readonly string[];
  step: number;
  busy: boolean;
  error: string;
  submitLabel: string;
  onBack: () => void;
  onSubmit: () => void;
  children: ReactNode;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  const last = step === steps.length - 1;

  useEffect(() => heading.current?.focus(), [step]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!busy) onSubmit();
  }

  return (
    <div className="max-w-3xl">
      <div className="mb-5">
        <progress aria-label="Wizard progress" value={step + 1} max={steps.length} className="h-2 w-full accent-brand-600" />
        <ol aria-label="Steps" className="mt-2 grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
          {steps.map((label, index) => (
            <li key={label} aria-current={index === step ? "step" : undefined}
              className={index === step ? "font-semibold text-ink" : "text-muted"}>
              {index + 1}. {label}
            </li>
          ))}
        </ol>
      </div>
      <Card>
        <h2 ref={heading} tabIndex={-1} className="mb-4 text-base font-semibold text-ink">
          {steps[step]}
        </h2>
        <form onSubmit={submit} autoComplete="off">
          <fieldset disabled={busy}>{children}</fieldset>
          {error && <p role="alert" className="mt-4 text-sm text-red-700">{error}</p>}
          <div className="mt-6 flex justify-between gap-3">
            <Button variant="secondary" onClick={onBack} disabled={step === 0 || busy}>Back</Button>
            <Button type="submit" disabled={busy}>{busy ? "Saving…" : last ? submitLabel : "Continue"}</Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
