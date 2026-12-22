import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useMutation, useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { fetchEmployeeDocuments } from "@/lib/employee-documents-api";
import {
  changeKinds, changeOptions, compareChange, createChange, reviseChange, type SavedRevision,
  type Comparison, type Field, type Kind, type Proposal,
} from "@/lib/employment-change-api";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import type { EmploymentHistoryEntry as Entry } from "@/lib/people-api";
import { useCan } from "@/lib/use-can";

import styles from "./employment-change.module.css";

interface Props {
  id: string;
  viewer: number;
  employee: string;
  rows: Entry[];
}

const fields: Record<Field, string> = {
  department: "Department", position: "Position", supervisor: "Supervisor", employment_type: "Employment type",
};
const required: Record<Kind, Field> = {
  transfer: "department", promotion: "position", position: "position",
  supervisor: "supervisor", employment_type: "employment_type",
};
const empty = { department: "", position: "", supervisor: "", employment_type: "" };
const displayDate = (day: string) => formatDate(day + "T12:00:00");

function buildProposal(day: string, base: Entry, values: typeof empty): Proposal {
  const payload: Proposal = { effective_from: day, base_record_id: base.id };
  if (values.department) payload.department = Number(values.department);
  if (values.position) payload.position = Number(values.position);
  if (values.supervisor) payload.supervisor = values.supervisor === "none" ? null : Number(values.supervisor);
  if (values.employment_type) payload.employment_type = values.employment_type;
  return payload;
}

export function Compare({ result, types }: { result: Comparison; types: Record<string, string> }) {
  function label(row: Comparison["before"], field: Field) {
    if (field === "employment_type") return types[row.employment_type] ?? row.employment_type;
    const value = field === "position" ? row.job_title : field === "department" ? row.department_name : row.supervisor_name;
    if (field === "position" && !row.position) return value ? value + " (profile title)" : "No linked position";
    return value || (row[field] ? "#" + row[field] : "Unassigned");
  }
  return (
    <>
      <p>Effective {displayDate(result.effective_from)}</p>
      <table>
        <thead><tr><th>Field</th><th>Before</th><th>Proposed</th></tr></thead>
        <tbody>
          {(Object.keys(fields) as Field[]).map((field) => {
            const changed = result.changed_fields.includes(field);
            const same = changed && label(result.before, field) === label(result.after, field);
            return (
              <tr key={field}>
                <th scope="row">{fields[field]}</th>
                <td>{label(result.before, field)}{same && " #" + result.before[field]}</td>
                <td className={changed ? styles.changed : undefined}>
                  {label(result.after, field)}{same && " #" + result.after[field]}
                  {changed && <small>Changed</small>}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {result.warnings.map((warning) => <p className={styles.warning} key={warning}>{warning}</p>)}
      {result.next_record_on && <p>Next recorded change on {displayDate(result.next_record_on)}</p>}
    </>
  );
}

function Evidence({ viewer, id, selected, toggle }: Pick<Props, "id" | "viewer"> & {
  selected: number[]; toggle: (doc: number) => void;
}) {
  const [page, setPage] = useState(1);
  const docs = useQuery({
    queryKey: ["employment-evidence", viewer, id, page],
    queryFn: ({ signal }) => fetchEmployeeDocuments("hr", page, "", signal, Number(id)),
    retry: false, gcTime: 0,
  });
  return (
    <details className={styles.evidence}>
      <summary>Supporting documents ({selected.length} selected)</summary>
      {docs.isPending ? <p>Loading documents…</p> : docs.isError ? (
        <Button type="button" variant="secondary" onClick={() => void docs.refetch()}>Retry documents</Button>
      ) : (
        <>
          {!docs.data.count && <p>No available documents. Upload files from the Documents tab.</p>}
          {docs.data.results.filter((doc) => doc.employee === Number(id)).map((doc) => (
            <label key={doc.id}>
              <input type="checkbox" checked={selected.includes(doc.id)} onChange={() => toggle(doc.id)} />
              {doc.title} · {doc.original_name}
            </label>
          ))}
          {docs.data.previous && <Button type="button" variant="secondary" onClick={() => setPage(page - 1)}>Previous</Button>}
          {docs.data.next && <Button type="button" variant="secondary" onClick={() => setPage(page + 1)}>Next</Button>}
        </>
      )}
    </details>
  );
}

export function Editor({ id, viewer, rows, employee, close, documents, edit }: Props & {
  close: () => void; documents: boolean;
  edit?: { request: number; version: number; revision: SavedRevision; saved: () => void };
}) {
  const prior = edit?.revision;
  const proposalFields = prior?.proposal;
  const dialog = useRef<HTMLDialogElement>(null);
  const [day, setDay] = useState<string | null>(prior?.effective_from ?? null);
  const [kind, setKind] = useState<Kind>(prior?.kind ?? "promotion");
  const [values, setValues] = useState(() => ({
    department: String(proposalFields?.department ?? ""),
    position: String(proposalFields?.position ?? ""),
    supervisor: proposalFields?.supervisor === null ? "none" : String(proposalFields?.supervisor ?? ""),
    employment_type: proposalFields?.employment_type ?? "",
  }));
  function resetAssignments() {
    if (Object.values(values).some(Boolean) && !window.confirm("Changing the date or type resets assignment choices. Continue?")) return false;
    setValues(empty);
    return true;
  }
  const [reason, setReason] = useState(prior?.justification ?? "");
  const [selected, setSelected] = useState<number[]>(prior?.document_ids ?? []);
  const options = useQuery({
    queryKey: ["employment-options", viewer, id, day],
    queryFn: ({ signal }) => changeOptions(id, day ?? "", signal),
    enabled: day !== "", retry: false, gcTime: 0, refetchOnWindowFocus: false,
  });
  const data = options.data;
  const date = day ?? data?.effective_from ?? "";
  const base = rows.find((entry) => entry.effective_from <= date);
  const department = values.department ? Number(values.department) : base?.department;
  const positions = data?.positions.filter((p) => p.department === null || p.department === department);
  const proposal = base && values[required[kind]] ? buildProposal(date, base, values) : null;
  const preview = useQuery({
    queryKey: ["employment-preview", viewer, id, proposal],
    queryFn: ({ signal }) => compareChange(id, proposal!, signal),
    enabled: !!proposal && options.isSuccess, retry: false, gcTime: 0,
  });
  const save = useMutation({
    mutationFn: (body: Parameters<typeof createChange>[1]) => edit
      ? reviseChange(Number(id), edit.request, edit.version, body)
      : createChange(id, body),
    onSuccess: () => edit?.saved(),
    retry: false, gcTime: 0,
  });
  const valid = options.isSuccess && !options.isFetching && preview.isSuccess && !preview.isFetching &&
    preview.data.changed_fields.includes(required[kind]) && preview.data.base_record_id === base?.id &&
    preview.data.effective_from === date && !!reason.trim();
  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => element.close();
  }, []);

  function dismiss() {
    if (save.isPending) return;
    const dirty = reason || selected.length || Object.values(values).some(Boolean);
    if (save.isSuccess || !dirty || window.confirm("Discard this unsaved proposal?")) close();
  }

  return createPortal(
    <dialog ref={dialog} className={styles.dialog} aria-labelledby="employment-change-title"
      onCancel={(event) => { event.preventDefault(); dismiss(); }}>
      <header>
        <h2 id="employment-change-title">{edit ? "Edit employment change" : "New employment change"}</h2>
        <p>{employee}</p>
      </header>
      {save.isSuccess ? (
        <div className={styles.done}>
          <p role="status">Draft {save.data.reference} saved · Version {save.data.version}</p>
          <Button onClick={close}>{edit ? "Back to requests" : "Back to employment history"}</Button>
        </div>
      ) : (
        <form onSubmit={(event) => {
          event.preventDefault();
          if (!proposal || !valid || save.isPending) return;
          save.mutate({ kind, proposal, justification: reason.trim(), document_ids: documents || edit ? selected : [] });
        }}>
          <div className={styles.layout}>
            <fieldset disabled={save.isPending}>
              <div className={styles.grid}>
                <label>Change type
                  <select value={kind} onChange={(e) => { if (resetAssignments()) { setKind(e.target.value as Kind); save.reset(); } }}>
                    {Object.entries(changeKinds).map(([value, title]) => <option key={value} value={value}>{title}</option>)}
                  </select>
                </label>
                <label>Effective date
                  <input required type="date" min="0001-01-01" max="9999-12-31" value={date}
                    onChange={(e) => { if (resetAssignments()) { setDay(e.target.value); save.reset(); } }} />
                </label>
                {(Object.keys(fields) as Field[]).map((field) => (
                  <label key={field}>{fields[field]}{required[kind] === field && " *"}
                    <select value={values[field]} required={required[kind] === field} disabled={!data || !base}
                      onChange={(e) => {
                        setValues({ ...values, [field]: e.target.value, ...(field === "department" ? { position: "" } : {}) });
                        save.reset();
                      }}>
                      <option value="">{required[kind] === field ? "Choose " + fields[field].toLowerCase() : "Keep existing"}</option>
                      {field === "department" && data?.departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                      {field === "position" && positions?.map((p) => <option key={p.id} value={p.id}>{p.title}{p.department === null && " (any department)"}</option>)}
                      {field === "supervisor" && <option value="none">Remove supervisor</option>}
                      {field === "supervisor" && data?.supervisors.map((s) => (
                        <option key={s.id} value={s.id}>{s.name || "Staff"} · {s.employee_id}</option>
                      ))}
                      {field === "employment_type" && data && Object.entries(data.employment_types).map(([key, title]) => (
                        <option value={key} key={key}>{title}</option>
                      ))}
                    </select>
                  </label>
                ))}
              </div>
              {base && positions && required[kind] === "position" &&
                !positions.some((item) => item.id !== base.position) && (
                  <p className={styles.hint}>No other active position is available for this department. Choose another department or ask HR to add a position.</p>
                )}
              <label>Justification *
                <textarea required maxLength={2000} rows={3} value={reason}
                  onChange={(e) => { setReason(e.target.value); save.reset(); }} />
              </label>
              {documents && <Evidence id={id} viewer={viewer} selected={selected} toggle={(doc) => {
                setSelected((list) => list.includes(doc) ? list.filter((x) => x !== doc) : [...list, doc]);
                save.reset();
              }} />}
            </fieldset>
            <section className={styles.review} aria-live="polite">
              <h3>Review changes</h3>
              {options.isError ? (
                <><p>{firstError(options.error)}</p><Button type="button" onClick={() => void options.refetch()}>Retry options</Button></>
              ) : !date && day === "" ? <p>Choose an effective date.</p>
                : !data ? <p>Loading options…</p>
                : !base ? <p>No employment record is effective on this date.</p>
                : !proposal ? <p>Choose a new {fields[required[kind]].toLowerCase()} to see the comparison.</p>
                : preview.isFetching ? <p>Checking the proposed assignment…</p>
                : preview.isError ? (
                  <><p role="alert">{firstError(preview.error)}</p>
                    <Button type="button" variant="secondary" onClick={() => void preview.refetch()}>Retry preview</Button></>
                ) : preview.data ? (
                  <>
                    <Compare result={preview.data} types={data.employment_types} />
                    {!preview.data.changed_fields.includes(required[kind]) && <p role="alert">The selected change type requires a different {fields[required[kind]].toLowerCase()}.</p>}
                  </>
                ) : null}
            </section>
          </div>
          {save.isError && <p className={styles.error} role="alert">{firstError(save.error)}</p>}
          <footer>
            <span>Draft only. Employment records stay unchanged.</span>
            <Button type="button" variant="secondary" disabled={save.isPending} onClick={dismiss}>Cancel</Button>
            <Button type="submit" disabled={!valid || save.isPending}>{save.isPending ? "Saving…" : edit ? "Save revision" : "Save draft"}</Button>
          </footer>
        </form>
      )}
    </dialog>, document.body,
  );
}

export function EmploymentChange(props: Props) {
  const { ready, can } = useCan();
  const [open, setOpen] = useState(false);
  if (!ready || !can("people.view_records") || !can("people.edit_records")) return null;
  const documents = can("people.view_documents") || can("people.manage_documents") ||
    can("people.view_contracts") || can("people.manage_contracts");
  return (
    <>
      <button type="button" className={styles.launch} onClick={() => setOpen(true)}>New employment change</button>
      {open && <Editor {...props} documents={documents} close={() => setOpen(false)} />}
    </>
  );
}
