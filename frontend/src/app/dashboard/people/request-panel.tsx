"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { apiClient } from "@/lib/api-client";
import { changeKinds, draftPath, requestDetails, type ReviewEvent, type SavedRevision } from "@/lib/employment-change-api";
import { downloadEmployeeDocument } from "@/lib/employee-documents-api";
import { formatDateTime } from "@/lib/format";
import { firstError } from "@/lib/errors";
import { fetchEmploymentHistory, type EmploymentHistoryEntry } from "@/lib/people-api";
import { EMPLOYMENT_TYPE_LABELS } from "@/lib/team-api";
import { useCan } from "@/lib/use-can";
import type { Row } from "./change-register";
import { Compare, Editor } from "./[id]/employment-change";
import css from "./request-panel.module.css";

interface Props {
  row: Row;
  viewer: number;
  editor: boolean;
  done: (message: string) => void;
}

interface DocumentScope {
  viewer: number;
  employee: number;
}

async function documentTitle(employee: number, id: number, signal: AbortSignal) {
  const { data } = await apiClient.get<{ id: number; employee: number; title: string; original_name: string }>(
    `/people/documents/${id}/`, { signal, params: { employee } },
  );
  if (data.employee !== employee || data.id !== id) throw new Error("Document unavailable");
  return { id: data.id, title: data.title, original_name: data.original_name };
}

function DocumentTitle({ viewer, employee, id }: DocumentScope & { id: number }) {
  const title = useQuery({
    queryKey: ["change-document-title", viewer, employee, id],
    queryFn: ({ signal }) => documentTitle(employee, id, signal),
    retry: false, gcTime: 0,
  });
  const download = useMutation({
    mutationFn: (item: { id: number; original_name: string }) => downloadEmployeeDocument("hr", item),
    retry: false, gcTime: 0,
  });
  if (title.isPending) return <li>Loading title…</li>;
  if (title.isError) return <li>Document unavailable</li>;
  const item = title.data;
  return <li>{item.title}{" "}
    <Button variant="ghost" disabled={download.isPending} onClick={() => download.mutate(item)}>
      {download.isPending ? "Downloading…" : "Download"}
    </Button>
    {download.isError && <span role="alert">Could not download this document.</span>}
  </li>;
}

function EvidenceTitles({ viewer, employee, ids }: DocumentScope & { ids: number[] }) {
  const [open, setOpen] = useState(false);
  if (!ids.length) return <p>No documents visible.</p>;
  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>{ids.length} supporting {ids.length === 1 ? "document" : "documents"}</summary>
      {open && <ul>{ids.map((id) => (
        <DocumentTitle key={id} viewer={viewer} employee={employee} id={id} />
      ))}</ul>}
    </details>
  );
}

function Revision({ item, viewer, employee }: DocumentScope & { item: SavedRevision }) {
  return (
    <div className={css.summary}>
      <div>
        <h3>{changeKinds[item.kind]} · Revision {item.number}</h3>
        <Compare result={item.comparison} types={EMPLOYMENT_TYPE_LABELS} />
      </div>
      <aside>
        <h3>Justification</h3>
        <p className={css.reason}>{item.justification}</p>
        <h3>Supporting documents</h3>
        <EvidenceTitles viewer={viewer} employee={employee} ids={item.document_ids} />
      </aside>
    </div>
  );
}

function EditRequest({ row, viewer, version, revision, documents, close, saved }: {
  row: Row; viewer: number; version: number; revision: SavedRevision; documents: boolean;
  close: () => void; saved: () => void;
}) {
  const id = String(row.employee);
  const history = useQuery({
    queryKey: ["change-edit-history", viewer, id, version],
    queryFn: async ({ signal }) => {
      const rows: EmploymentHistoryEntry[] = [];
      for (let page = 1; ; page++) {
        const result = await fetchEmploymentHistory(id, page, signal);
        rows.push(...result.results);
        if (!result.next) return rows;
      }
    },
    retry: false, gcTime: 0, refetchOnWindowFocus: false,
  });
  if (!history.isSuccess) return (
    <div className={css.actions}>
      {history.isError ? <p role="alert">{firstError(history.error)}</p> : <p>Loading employment history…</p>}
      <Button variant="secondary" onClick={close}>Cancel</Button>
    </div>
  );
  return <Editor id={id} viewer={viewer} employee={row.employee_name || row.staff_number}
    rows={history.data} documents={documents} close={close}
    edit={{ request: row.request_id, version, revision, saved }} />;
}

const outcomes = {
  returned: "Returned for correction", rejected: "Rejected", withdrawn: "Withdrawn by requester", approved: "Approved",
};

function ReviewHistory({ events, assigned }: { events: ReviewEvent[]; assigned: boolean }) {
  return <section className={css.history} aria-label="Review history">
    <h3>Review history</h3>
    <ol>{events.map((event) => (
      <li key={event.number}>
        <strong>Revision {event.number} · {event.decision ? outcomes[event.decision.outcome]
          : assigned ? "Awaiting your review" : "Awaiting review"}</strong>
        <p>Submitted {formatDateTime(event.submitted_at)} · {event.skipped_primary ? "Alternate" : "Primary"} reviewer
          {" "}{event.reviewer}</p>
        {event.decision && <p>{event.decision.outcome === "withdrawn" ? "Withdrawn" : "Decision recorded"}
          {" "}{formatDateTime(event.decision.decided_at)}</p>}
        {event.decision?.comment && <p className={css.reason}>{event.decision.comment}</p>}
      </li>
    ))}</ol>
  </section>;
}

type Action = "submit" | "cancel";

export function RequestPanel({ row, viewer, editor, done }: Props) {
  const client = useQueryClient();
  const { can } = useCan();
  const owner = row.is_owner && editor;
  const documents = can("people.view_documents") || can("people.manage_documents") ||
    can("people.view_contracts") || can("people.manage_contracts");
  const [editing, setEditing] = useState(false);
  const [action, setAction] = useState<Action | null>(null);
  const detail = useQuery({
    queryKey: ["change-detail", viewer, owner, row.request_id, row.number, row.state, row.submission_id],
    queryFn: ({ signal }) => requestDetails(row.employee, row.request_id, row.submission_id, owner, signal),
    gcTime: 0, retry: false, refetchOnWindowFocus: false,
  });
  function finish(message: string) {
    void client.invalidateQueries({ queryKey: ["people", "employment-changes"], refetchType: "none" });
    done(row.reference + " · " + message);
  }
  const update = useMutation({
    mutationFn: async ({ operation, version }: { operation: Action; version: number }) => {
      await apiClient.post(draftPath(row.employee, row.request_id) + operation + "/", { version });
    },
    retry: false, gcTime: 0,
    onSuccess: (_, input) => finish(input.operation === "submit" ? "Submitted for approval" : "Request cancelled"),
    onError: () => { void client.invalidateQueries({ queryKey: ["people", "employment-changes"] }); },
  });
  if (detail.isPending) return <p role="status">Loading request…</p>;
  if (detail.isError) return (
    <div className={css.actions} role="alert">
      <p>{firstError(detail.error)}</p>
      <Button variant="secondary" onClick={() => void detail.refetch()}>Try again</Button>
    </div>
  );
  const { reference, version, revisions, workflow_status: status, history } = detail.data;
  const [latest, ...past] = revisions;
  const expected = ["scheduled", "due", "applied", "blocked", "failed"].includes(row.state) ? "approved" : row.state;
  if (reference !== row.reference || latest?.number !== row.number || status !== expected) {
    return <p role="alert">This request changed. Refresh the register to see its latest revision.</p>;
  }
  const editable = owner && ["draft", "returned", "withdrawn"].includes(status);
  const submit = editable && status === "draft" && can("people.submit_employment_changes");
  return (
    <section className={css.panel} aria-label={reference + " details"}>
      <Revision item={latest} viewer={viewer} employee={row.employee} />
      {history && history.length > 0 && <ReviewHistory events={history}
        assigned={history[0].is_reviewer && can("people.approve_employment_changes")} />}
      {past.length > 0 && <details>
        <summary>Previous revisions ({past.length})</summary>
        {past.map((item) => <Revision key={item.number} item={item} viewer={viewer} employee={row.employee} />)}
      </details>}
      {editable && !submit && status !== "draft" && <p>Save a new revision before submitting again.</p>}
      {editing && <EditRequest row={row} viewer={viewer} revision={latest} version={version}
        documents={documents} close={() => setEditing(false)} saved={() => finish("New revision saved")} />}
      {editable && !editing && (!action ? (
        <div className={css.actions}>
          <Button variant="secondary" onClick={() => setEditing(true)}>Edit draft</Button>
          <Button variant="ghost" className="text-red-800" onClick={() => setAction("cancel")}>Cancel request</Button>
          {submit && <Button onClick={() => setAction("submit")}>Submit for approval</Button>}
        </div>
      ) : (
        <div className={css.actions}>
          <p>{action === "cancel" ? "Cancel this request? It will stay in the register and cannot be edited."
            : "Send this revision for review? It will be locked while awaiting a decision."}</p>
          <Button variant="secondary" disabled={update.isPending}
            onClick={() => { setAction(null); update.reset(); }}>Go back</Button>
          <Button disabled={update.isPending || update.isError || (action === "submit" && !submit)}
            onClick={() => update.mutate({ operation: action, version })}>
            {update.isPending ? "Saving…" : action === "cancel" ? "Confirm cancellation" : "Confirm submission"}
          </Button>
          {update.isError && <p role="alert">{firstError(update.error)} Close and reopen the row before retrying.</p>}
        </div>
      ))}
    </section>
  );
}
