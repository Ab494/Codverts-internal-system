import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { firstError } from "@/lib/errors";
import { fetchPersonalDetails, updatePersonalDetails, type PersonalDetails } from "@/lib/people-api";

const blank: PersonalDetails = { date_of_birth: null, emergency_contact_name: "", emergency_contact_phone: "" };
const inputStyle = "mt-1 h-[48px] text-[0.9rem] font-normal";
const buttonStyle = "min-h-[44px] text-[0.9rem]";

function todayInNairobi() {
  return new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Africa/Nairobi", year: "numeric", month: "2-digit", day: "2-digit",
  }).format(new Date());
}

function changesFor(draft: PersonalDetails, current?: PersonalDetails) {
  const changes: Partial<PersonalDetails> = {};
  const base = current ?? blank;
  if (draft.date_of_birth !== base.date_of_birth) changes.date_of_birth = draft.date_of_birth;
  for (const key of ["emergency_contact_name", "emergency_contact_phone"] as const) {
    if (draft[key] === base[key]) continue;
    const value = draft[key].trim();
    if (value !== base[key]) changes[key] = value;
  }
  return changes;
}

type Props = {
  id: string;
  canRead: boolean;
  canEdit: boolean;
  renderOverview: (birth?: string | null) => ReactNode;
};

export function PersonalDetailsPanel({ id, canRead, canEdit, renderOverview }: Props) {
  const [current, setCurrent] = useState<PersonalDetails>();
  const [draft, setDraft] = useState<PersonalDetails>();
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [today] = useState(todayInNairobi);
  const saving = useRef<AbortController | null>(null);

  // Keep protected values local to this employee, operator and open section.
  useEffect(() => {
    if (!canRead) return;
    const request = new AbortController();
    fetchPersonalDetails(id, request.signal).then((data) => {
      if (!request.signal.aborted) setCurrent(data);
    }).catch(() => {
      if (!request.signal.aborted) setFailed(true);
    });
    return () => request.abort();
  }, [id, canRead, attempt]);

  useEffect(() => () => saving.current?.abort(), []);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canEdit || !draft || saving.current) return;
    const changes = changesFor(draft, current);
    if (!Object.keys(changes).length) return;
    if (changes.date_of_birth && changes.date_of_birth > todayInNairobi()) {
      setError("Choose today or an earlier date.");
      return;
    }
    const phone = changes.emergency_contact_phone;
    if (phone && (!/^\+?[0-9 ()-]+$/.test(phone) || !/[0-9]/.test(phone))) {
      setError("Check the emergency phone number. Use digits, spaces, parentheses, hyphens or a leading +.");
      return;
    }
    const request = new AbortController();
    saving.current = request;
    setBusy(true);
    setError("");
    try {
      await updatePersonalDetails(id, changes, request.signal);
      if (request.signal.aborted) return;
      setDraft(undefined);
      setSaved(true);
      if (canRead) {
        setCurrent(undefined);
        setAttempt((value) => value + 1);
      }
    } catch (cause) {
      if (request.signal.aborted) return;
      const status = (cause as { response?: { status?: number } })?.response?.status;
      if (status === 403 || status === 401) {
        setDraft(undefined);
        setCurrent(undefined);
        setFailed(true);
      } else {
        setError(status === 400 ? firstError(cause) : "Save could not be confirmed. Check the record before trying again.");
      }
    } finally {
      saving.current = null;
      if (!request.signal.aborted) setBusy(false);
    }
  }

  const overview = renderOverview(canRead && !failed ? current?.date_of_birth : undefined);
  if (!canRead && !canEdit) return overview;
  if (failed) return (
    <>
      {overview}
      <EmptyState
        title={saved ? "Changes saved. Couldn’t reload personal details." : "Personal details unavailable"}
        action={canRead ? <Button variant="secondary" onClick={() => {
          setFailed(false);
          setAttempt((value) => value + 1);
        }}>Try again</Button> : undefined}
      />
    </>
  );
  if (canRead && !current) return <>{overview}<Skeleton className="mt-4 h-32 w-full" /></>;

  return (
    <>
      {overview}
      <Card className="mt-4 rounded-[10px] shadow-none">
        <header className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-[1.2rem] font-semibold">{draft ? "Edit personal details" : "Emergency contact"}</h2>
          {canEdit && !draft && (
            <Button className={buttonStyle} onClick={() => {
              setDraft(current ?? blank);
              setSaved(false);
              setError("");
            }}>{canRead ? "Edit details" : "Update details"}</Button>
          )}
        </header>
        {saved && <p role="status" className="mb-4 text-[0.9rem]">Personal details saved.</p>}
        {!canRead && (
          <p className="mb-4 text-[0.9rem] text-muted">
            You can update details without seeing saved values. Leave a field blank to keep its current value.
          </p>
        )}
        {draft && canEdit ? (
          <form autoComplete="off" onSubmit={save}>
            <fieldset disabled={busy} className="grid min-w-0 gap-4 text-[0.9rem] font-medium lg:grid-cols-3">
              <label className="min-w-0">Date of birth
                <Input type="date" className={inputStyle} max={today} value={draft.date_of_birth ?? ""}
                  onChange={(event) => setDraft({ ...draft, date_of_birth: event.target.value || null })} />
              </label>
              <label className="min-w-0">Emergency contact name
                <Input className={inputStyle} maxLength={120} value={draft.emergency_contact_name}
                  onChange={(event) => setDraft({ ...draft, emergency_contact_name: event.target.value })} />
              </label>
              <label className="min-w-0">Emergency contact phone
                <Input className={inputStyle} type="tel" maxLength={30} value={draft.emergency_contact_phone}
                  onChange={(event) => setDraft({ ...draft, emergency_contact_phone: event.target.value })} />
              </label>
            </fieldset>
            {canRead && <p className="mt-3 text-[0.85rem] text-muted">Clearing a field removes its saved value.</p>}
            {error && <p role="alert" className="mt-3 text-[0.9rem] text-red-700">{error}</p>}
            <div className="mt-5 flex flex-wrap justify-end gap-3 border-t border-line pt-4">
              <Button className={buttonStyle} variant="secondary" disabled={busy} onClick={() => setDraft(undefined)}>Cancel</Button>
              <Button className={buttonStyle} type="submit" disabled={busy || !Object.keys(changesFor(draft, current)).length}>
                {busy ? "Saving…" : "Save changes"}
              </Button>
            </div>
          </form>
        ) : current && canRead ? (
          <dl className="grid gap-4 text-[0.9rem] font-medium [overflow-wrap:anywhere] sm:grid-cols-2">
            <div>
              <dt className="mb-1 text-[0.85rem] text-muted">Full name</dt>
              <dd>{current.emergency_contact_name || "Not on file"}</dd>
            </div>
            <div>
              <dt className="mb-1 text-[0.85rem] text-muted">Phone</dt>
              <dd>{current.emergency_contact_phone || "Not on file"}</dd>
            </div>
          </dl>
        ) : null}
      </Card>
    </>
  );
}
