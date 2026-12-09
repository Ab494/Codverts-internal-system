"use client";

import { Layers, ShieldCheck, CircleAlert, ArrowRight } from "lucide-react";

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
      color: "#17a2b8",
    },
    {
      label: "Ready",
      value: ready,
      description: "Available for password changes",
      icon: ShieldCheck,
      filter: "Ready",
      color: "#2e9b78",
    },
    {
      label: "Needs attention",
      value: total - ready,
      description: "Require connection or review",
      icon: CircleAlert,
      filter: "attention",
      color: "#fd7e14",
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
            style={{ backgroundColor: card.color }}
            className={`group flex h-full flex-col overflow-hidden
              rounded-card text-left text-white shadow-sm
              focus-visible:outline-2 focus-visible:outline-offset-2
              focus-visible:outline-brand-600
              ${active ? "ring-2 ring-brand-600 ring-offset-2" : ""}`}
          >
            <div className="relative w-full flex-1 p-4">
              <Icon
                className="absolute right-3 top-3 h-14 w-14 opacity-20"
                aria-hidden="true"
              />
              <div className="text-3xl font-bold tabular-nums">
                {card.value}
              </div>
              <div className="mt-1 text-sm">{card.label}</div>
              <div className="text-xs opacity-90">
                {card.description}
              </div>
            </div>

            <div className="flex w-full items-center justify-center
              gap-1 bg-black/10 py-1.5 text-xs
              transition-colors group-hover:bg-black/20">
              View systems
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </div>
          </button>
        );
      })}
    </div>
  );
}
