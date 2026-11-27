import { ChevronDown } from "lucide-react";
import type { ReactNode } from "react";

export function Explain({ value, steps }: { value: ReactNode; steps: readonly string[] }) {
  return (
    <details className="group max-w-prose">
      <summary className="inline-flex min-h-11 cursor-pointer list-none items-center gap-1.5 rounded-control text-sm font-medium text-ink underline decoration-gray-400 underline-offset-4 hover:decoration-current focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600 [&::-webkit-details-marker]:hidden">
        {value}
        <ChevronDown aria-hidden="true" className="h-4 w-4 shrink-0 group-open:rotate-180" />
      </summary>
      <div className="rounded-control border border-line bg-surface px-3 py-2 text-sm text-ink">
        <p className="font-medium">How this was worked out</p>
        <ol className="mt-1 list-decimal space-y-1 pl-5 text-muted">
          {steps.map((step) => <li key={step}>{step}</li>)}
        </ol>
      </div>
    </details>
  );
}
