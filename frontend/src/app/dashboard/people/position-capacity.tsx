"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Pagination } from "@/components/ui/pagination";
import { firstError } from "@/lib/errors";
import { fetchCapacityHistory, saveCapacity, type CapacityRevision, type PositionRow } from "@/lib/positions-api";
import ui from "./workspace.module.css";

interface Props {
  row: PositionRow;
  viewer: number;
  onDismiss: () => void;
  onSaved: (revision: CapacityRevision) => void;
}

function proposedLimit(text: string, clear: boolean) {
  if (clear) return null;
  if (!/^\d+$/.test(text) || Number(text) > 2147483647) return undefined;
  return Number(text);
}

function balance(limit: number | null | undefined, occupied: number) {
  return {
    vacant: limit == null ? "—" : Math.max(0, limit - occupied),
    excess: limit == null ? "—" : Math.max(0, occupied - limit),
  };
}

const reportingDate = new Intl.DateTimeFormat("en-GB", {
  day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
});

const timestamp = new Intl.DateTimeFormat("en-GB", {
  day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZoneName: "short",
});

export function CapacityDialog({ row, viewer, onDismiss, onSaved }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const [text, setText] = useState(String(row.authorized_headcount ?? ""));
  const [clear, setClear] = useState(false);
  const [reason, setReason] = useState("");
  const history = useQuery({
    queryKey: ["position-capacity", viewer, row.id, page],
    queryFn: ({ signal }) => fetchCapacityHistory(row.id, page, signal),
    gcTime: 0,
    retry: false,
  });
  const save = useMutation({
    mutationFn: saveCapacity,
    retry: false,
    onSuccess: (revision) => {
      void client.invalidateQueries({ queryKey: ["position-capacity", viewer, row.id] });
      onSaved(revision);
    },
    onSettled: () => {
      void client.invalidateQueries({ queryKey: ["people", "positions"] });
    },
  });
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  const result = history.data;
  const current = row.authorized_headcount;
  const occupied = row.current_assignments;
  const limit = proposedLimit(text, clear);
  const next = balance(limit, occupied);
  // Revisions are append-only, numbered from one, with one row per revision.
  const stale = result !== undefined && result.count !== row.capacity_version;
  const changed = limit !== undefined && limit !== current;
  const ready = changed && !!reason.trim() && !stale && !save.isPending;
  return (
    <dialog ref={dialog} aria-labelledby="capacity-heading" className={`${ui.dialog} ${ui.capacity}`}
      onCancel={(e) => { e.preventDefault(); if (!save.isPending) onDismiss(); }}>
      <form onSubmit={(event) => {
        event.preventDefault();
        if (!ready || limit === undefined) return;
        save.mutate({ id: row.id, version: row.capacity_version, headcount: limit, reason });
      }}>
        <h2 id="capacity-heading">Position capacity</h2>
        <p className={ui.context}>{row.title} · {row.position_code} · {row.department_name ?? "Global"}</p>
        <p>{occupied} occupied as of {reportingDate.format(new Date(row.as_of + "T00:00:00Z"))} · {row.is_active ? "Active" : "Inactive"}</p>
        {(row.over_capacity ?? 0) > 0 && (
          <p className={ui.warning} role="status">
            Currently over capacity by {row.over_capacity}. {occupied} occupied, {current} authorized.
          </p>
        )}
        <fieldset disabled={save.isPending || stale}>
          <label>Authorized headcount
            <input type="text" inputMode="numeric" placeholder="Enter a whole number" disabled={clear}
              value={clear ? "" : text} onChange={(e) => setText(e.target.value)}
              aria-invalid={!clear && text !== "" && limit === undefined} />
          </label>
          {limit === undefined && text !== "" && <p role="alert">Enter a whole number from 0 to 2,147,483,647.</p>}
          {current !== null && (
            <label className={ui.clearLimit}>
              <input type="checkbox" checked={clear} onChange={(e) => setClear(e.target.checked)} />
              Remove the headcount limit
            </label>
          )}
          <p>Zero authorizes no staff. An unset limit leaves vacancies and overcapacity uncalculated.</p>
          <div aria-live="polite">
            <table aria-label="Headcount comparison">
              <thead><tr><th>Measure</th><th>Current</th><th>Proposed</th></tr></thead>
              <tbody>
                <tr><th scope="row">Authorized</th><td>{current ?? "Not set"}</td><td>{clear ? "Not set" : limit ?? "—"}</td></tr>
                <tr><th scope="row">Vacant</th><td>{row.vacant ?? "—"}</td><td>{next.vacant}</td></tr>
                <tr><th scope="row">Over capacity</th><td>{row.over_capacity ?? "—"}</td><td>{next.excess}</td></tr>
              </tbody>
            </table>
            {changed && limit != null && limit < occupied && (
              <p className={ui.warning}>This would put the position over capacity by {occupied - limit}. Existing assignments will stay in place.</p>
            )}
          </div>
          {row.capacity_version === 0 && <p>Saving the first revision locks the position title and department to preserve history.</p>}
          <label>Reason for change
            <textarea rows={2} required maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
          </label>
        </fieldset>
        {stale ? <p role="alert">A newer revision exists. Close this form and refresh the register before editing.</p>
          : save.isError && <p role="alert">{firstError(save.error)}</p>}
        <div className={ui.actions}>
          <Button type="button" variant="secondary" disabled={save.isPending} onClick={onDismiss}>Close</Button>
          <Button type="submit" disabled={!ready}>{save.isPending ? "Saving…" : clear ? "Remove limit" : "Save capacity"}</Button>
        </div>
      </form>
      <section className={ui.revisions} aria-label="Capacity history">
        <h3>Revision history</h3>
        {history.isPending ? <p>Loading revisions…</p> : history.isError ? (
          <p role="alert">Couldn’t load revisions. <Button type="button" onClick={() => void history.refetch()}>Retry</Button></p>
        ) : result?.count ? (
          <>
            <ol>{result.results.map((entry) => (
              <li key={entry.version}>
                <strong>Revision {entry.version} · Authorized {entry.authorized_headcount ?? "not set"}</strong>
                <p>{entry.recorded_by_name ? `${entry.recorded_by_name} (#${entry.recorded_by})` : `User #${entry.recorded_by}`}</p>
                <p><time dateTime={entry.recorded_at}>{timestamp.format(new Date(entry.recorded_at))}</time></p>
                <div>{entry.reason}</div>
              </li>
            ))}</ol>
            {(result.next || result.previous) && <Pagination page={page} count={result.count}
              hasNext={!!result.next} hasPrevious={!!result.previous} noun="revisions" onPageChange={setPage} />}
          </>
        ) : <p>No capacity changes recorded.</p>}
      </section>
    </dialog>
  );
}
