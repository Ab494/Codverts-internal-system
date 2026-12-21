"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import type { Column } from "@/components/ui/data-table";
import type { PositionRow } from "@/lib/positions-api";
import ui from "./workspace.module.css";

export const movementColumns: Column<PositionRow>[] = [
  { header: "Incoming", className: ui.metric, cell: (row) => row.projection?.incoming ?? "—" },
  { header: "Outgoing", className: ui.metric, cell: (row) => row.projection?.outgoing ?? "—" },
  { header: "Projected staff", className: ui.metric, cell: (row) => <strong className={ui.projected}>{row.projection?.occupied ?? "—"}</strong> },
  { header: "Vacant", className: ui.metric, cell: (row) => row.projection?.vacant ?? "—" },
  { header: "Over capacity", className: ui.metric, cell: (row) => {
    const excess = row.projection?.over_capacity;
    return excess ? <strong>{excess}</strong> : excess ?? "—";
  } },
];

function tomorrow(day: string) {
  const date = new Date(day + "T00:00:00Z");
  date.setUTCDate(date.getUTCDate() + 1);
  return date.toISOString().slice(0, 10);
}

const calendar = new Intl.DateTimeFormat("en-GB", {
  day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
});

interface Props {
  asOf?: string;
  applied: string;
  onApply: (day: string) => void;
}

export function ForecastControls({ asOf, applied, onApply }: Props) {
  const [day, setDay] = useState(applied);
  const invalid = !!day && !!asOf && day <= asOf;
  return (
    <section className={ui.planning} aria-label="Workforce forecast">
      <form onSubmit={(event) => {
        event.preventDefault();
        if (day && !invalid) onApply(day);
      }}>
        <label htmlFor="position-date">Forecast date</label>
        <input id="position-date" type="date" required min={asOf ? tomorrow(asOf) : undefined}
          max="9999-12-31" value={day} onChange={(event) => setDay(event.target.value)} />
        <Button type="submit" disabled={!day || invalid || applied === day}>
          {applied ? "Update forecast" : "View forecast"}
        </Button>
        {applied && <Button type="button" variant="secondary" onClick={() => {
          setDay("");
          onApply("");
        }}>Back to current</Button>}
        {invalid && <span role="alert">Choose a future date.</span>}
      </form>
      {applied && (
        <div className={ui.forecastInfo}>
          <h2 aria-live="polite">Workforce forecast for {calendar.format(new Date(applied + "T00:00:00Z"))}</h2>
          <p>Incoming and outgoing compare assignments today with the selected date. Scheduled records and eligible approved changes count. Drafts and pending requests are excluded.</p>
          <p>Vacancies and overcapacity use current authorized headcount. Filters apply to current positions.</p>
        </div>
      )}
    </section>
  );
}
