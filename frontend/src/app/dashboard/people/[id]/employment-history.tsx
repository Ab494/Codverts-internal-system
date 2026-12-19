import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { fetchEmploymentHistory, type EmploymentHistoryEntry as Entry } from "@/lib/people-api";
import { EMPLOYMENT_TYPE_LABELS } from "@/lib/team-api";

import { EmploymentChange } from "./employment-change";
import styles from "./employment-history.module.css";

const reasons: Record<string, string> = {
  hired: "Hired",
  promotion: "Promotion",
  transfer: "Department transfer",
  supervisor: "Supervisor change",
  position: "Position assignment",
  status_change: "Status change",
  contract_change: "Contract change",
  correction: "Correction",
  left: "Left the company",
};

function date(day: string) {
  return formatDate(day + "T12:00:00");
}

function reason(row: Entry) {
  return reasons[row.reason] ?? row.reason.replaceAll("_", " ");
}

class HistoryChanged extends Error {}

// Date lookup and comparisons must include the boundary between API pages.
async function loadHistory(id: string, signal: AbortSignal) {
  const rows: Entry[] = [];
  const seen = new Set<number>();
  let total: number | undefined;
  for (let page = 1; ; page++) {
    const { count, results, next } = await fetchEmploymentHistory(id, page, signal);
    total ??= count;
    if (count !== total || (next && !results.length)) throw new HistoryChanged();
    for (const row of results) {
      if (seen.has(row.id)) throw new HistoryChanged();
      seen.add(row.id);
      rows.push(row);
    }
    if (!next) break;
    if (rows.length >= count) throw new HistoryChanged();
  }
  if (rows.length !== total) throw new HistoryChanged();
  return rows.sort((a, b) => b.effective_from.localeCompare(a.effective_from) || b.id - a.id);
}

function fields(row: Entry) {
  return [
    { name: "Position", key: row.position, value: row.position_title || "No linked position" },
    { name: "Department", key: row.department, value: row.department_name || "Unassigned" },
    { name: "Supervisor", key: row.supervisor, value: row.supervisor_name || "Unassigned" },
    { name: "Employment type", key: row.employment_type,
      value: EMPLOYMENT_TYPE_LABELS[row.employment_type] ?? row.employment_type },
    { name: "Employment status", key: row.status, value: row.status.replaceAll("_", " ") },
  ];
}

function Snapshot({ row, previous, superseded }: {
  row: Entry;
  previous?: Entry;
  superseded: boolean;
}) {
  const before = previous && fields(previous);
  const values = fields(row);
  const changes = before && values.filter((field, i) => field.key !== before[i].key).length;
  return (
    <article className={styles.snapshot}>
      <div className={styles.heading}>
        <h3>{reason(row)}</h3>
        <StatusBadge status={row.status} />
      </div>
      <p>Effective <time dateTime={row.effective_from}>{date(row.effective_from)}</time></p>
      {superseded && <p className={styles.notice}>Replaced by a later entry on the same date.</p>}
      <dl className={styles.facts}>
        {values.map((field, i) => {
          const old = before?.[i];
          const changed = old && old.key !== field.key;
          return (
            <div key={field.name}>
              <dt>{field.name}</dt>
              <dd>
                <span className={changed ? styles.changed : undefined}>{field.value}</span>
                {old && changed && (
                  <small>{old.value === field.value ? "Different assignment with the same name" : "Previously " + old.value}</small>
                )}
              </dd>
            </div>
          );
        })}
      </dl>
      <p className={styles.foot}>
        {previous
          ? (changes ? changes + (changes === 1 ? " field changed" : " fields changed") : "No displayed fields changed")
            + " since the previous entry on " + date(previous.effective_from) + "."
          : "First recorded employment entry."}
      </p>
    </article>
  );
}

function Timeline({ rows, id, viewer, employee }: { rows: Entry[]; id: string; employee: string; viewer?: number }) {
  const [day, setDay] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const index = day
    ? rows.findIndex((row) => row.effective_from <= day)
    : Math.max(0, rows.findIndex((row) => row.id === selected));
  const row = rows[index];
  const detail = useRef<HTMLDivElement>(null);
  const first = Math.floor(Math.max(index, 0) / 6) * 6;
  function choose(entry: Entry) {
    setDay("");
    setSelected(entry.id);
    const panel = detail.current;
    if (panel && panel.getBoundingClientRect().top < 0) panel.scrollIntoView({ block: "start" });
  }

  return (
    <section className={styles.workspace} aria-label="Employment history">
      <div className={styles.toolbar}>
        <div>
          <h2>Employment history</h2>
          <p>{rows.length === 1 ? "1 record" : rows.length + " records"} · Newest first</p>
        </div>
        <div className={styles.lookup}>
          <label>
            View as of
            <input type="date" value={day} max="9999-12-31" onChange={(event) => {
              setDay(event.target.value);
              setSelected(null);
            }} />
          </label>
          {(day || index > 0) && (
            <button type="button" onClick={() => { setDay(""); setSelected(null); }}>
              Latest record
            </button>
          )}
          {viewer !== undefined && <EmploymentChange id={id} viewer={viewer} employee={employee} rows={rows} />}
        </div>
      </div>
      <div className={styles.body}>
        <div ref={detail} className={styles.detail} aria-live="polite" aria-atomic="true">
          {row ? (
            <Snapshot row={row} previous={rows[index + 1]}
              superseded={rows[index - 1]?.effective_from === row.effective_from} />
          ) : (
            <div className={styles.snapshot}>
              <h3>No record effective by {date(day)}</h3>
              <p>The first entry takes effect on {date(rows[rows.length - 1].effective_from)}.</p>
            </div>
          )}
        </div>
        <div className={styles.rail}>
          <ol aria-label="Employment records">
            {rows.slice(first, first + 6).map((entry, i) => (
              <li key={entry.id}>
                <button type="button" aria-pressed={first + i === index} onClick={() => choose(entry)}>
                  <time dateTime={entry.effective_from}>{date(entry.effective_from)}</time>
                  <strong>{reason(entry)}</strong>
                  {(rows[first + i - 1]?.effective_from === entry.effective_from ||
                    rows[first + i + 1]?.effective_from === entry.effective_from) && <small>Record #{entry.id}</small>}
                </button>
              </li>
            ))}
          </ol>
          {rows.length > 6 && (
            <div className={styles.paging}>
              <button type="button" disabled={!first} onClick={() => choose(rows[first - 1])}>Newer</button>
              <span>{first + 1}–{Math.min(first + 6, rows.length)} of {rows.length}</span>
              <button type="button" disabled={first + 6 >= rows.length} onClick={() => choose(rows[first + 6])}>Older</button>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

export function EmploymentHistory({ id, viewer, employee }: { id: string; employee: string; viewer?: number }) {
  const history = useQuery({
    queryKey: ["people", id, "history", "timeline", viewer],
    queryFn: ({ signal }) => loadHistory(id, signal),
    retry: false,
  });
  if (history.isPending) return <Skeleton className="h-64 w-full" />;
  if (history.isError) return (
    <EmptyState title="Couldn’t load employment history"
      description={history.error instanceof HistoryChanged
        ? "History changed while loading. Reload to compare the latest records." : firstError(history.error)}
      action={<Button variant="secondary" onClick={() => void history.refetch()}>Try again</Button>} />
  );
  if (!history.data.length) return <EmptyState title="No employment history recorded"
    description="Employment records will appear here once they are added to this personnel file." />;
  return <Timeline key={viewer} rows={history.data} id={id} viewer={viewer} employee={employee} />;
}
