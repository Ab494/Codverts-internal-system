"use client";

import { Layers, ShieldCheck, CircleAlert, ArrowUpRight } from "lucide-react";

type SummaryCardsProps = {
  total: number;
  ready: number;
  selected: string;
  onSelect: (status: string) => void;
};

export function SummaryCards({
  total,
  ready,
  selected,
  onSelect,
}: SummaryCardsProps) {
  const cards = [
    {
      label: "Total systems",
      value: total,
      description: "All managed systems",
      icon: Layers,
      filter: "",
      iconStyle: "bg-brand-50 text-brand-600",
    },
    {
      label: "Ready",
      value: ready,
      description: "Available for password changes",
      icon: ShieldCheck,
      filter: "Ready",
      iconStyle: "bg-emerald-50 text-emerald-600",
    },
    {
      label: "Needs attention",
      value: total - ready,
      description: "Require connection or review",
      icon: CircleAlert,
      filter: "attention",
      iconStyle: "bg-amber-50 text-amber-600",
    },
  ];

  return (
    <div
      role="group"
      aria-label="Filter systems by readiness"
      className="grid gap-4 sm:grid-cols-3"
    >
      {cards.map((card) => {
        const Icon = card.icon;
        const active = selected === card.filter;

        return (
          <button
            key={card.label}
            type="button"
            aria-pressed={active}
            onClick={() => onSelect(card.filter)}
            className={`group relative rounded-xl border bg-surface p-3 text-left
              transition-all duration-200 hover:border-brand-300
              hover:shadow-sm focus-visible:outline-2
              focus-visible:outline-offset-2 focus-visible:outline-brand-600
              ${
                active
                  ? "border-brand-500 ring-1 ring-brand-500"
                  : "border-line"
              }`}
          >
            <div className="flex items-center justify-between">
              <div className={`rounded-lg p-2 ${card.iconStyle}`}>
                <Icon size={21} aria-hidden="true" />
              </div>

              <ArrowUpRight
                size={16}
                aria-hidden="true"
                className="text-gray-400 transition-colors group-hover:text-brand-600"
              />
            </div>

            <p className="mt-2 text-sm font-medium text-muted">
              {card.label}
            </p>

            <p className="mt-1 text-2xl font-bold tracking-tight text-ink tabular-nums">
              {card.value}
            </p>

            <p className="mt-1 text-xs text-muted">
              {card.description}
            </p>
          </button>
        );
      })}
    </div>
  );
}
