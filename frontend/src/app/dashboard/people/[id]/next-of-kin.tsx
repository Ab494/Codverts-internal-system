import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { firstError } from "@/lib/errors";
import { fetchKin, removeKin, saveKin, type KinContact, type KinInput } from "@/lib/next-of-kin-api";
import { fetchPersonalDetails } from "@/lib/people-api";

const fields = [
  ["full_name", "Full name", "text", 120, true],
  ["relationship", "Relationship", "text", 80, true],
  ["phone", "Phone", "tel", 30, true],
  ["alternative_phone", "Alternative phone", "tel", 30, false],
  ["email", "Email", "email", 254, false],
  ["address", "Residential address", "text", 300, false],
] as const;

const blank: KinInput = {
  full_name: "", relationship: "", phone: "", alternative_phone: "", email: "", address: "", is_primary: false,
};
const button = "min-h-[44px] text-[0.9rem]";
type Editor = { pk?: number; values: KinInput; locked: boolean };
type Props = { id: string; canEdit: boolean; canCopy: boolean };

export function NextOfKin({ id, canEdit, canCopy }: Props) {
  const [rows, setRows] = useState<KinContact[]>();
  const [attempt, setAttempt] = useState(0);
  const [failed, setFailed] = useState(false);
  const [editor, setEditor] = useState<Editor>();
  const [removing, setRemoving] = useState<number>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchKin(id, controller.signal).then((data) => {
      if (!controller.signal.aborted) setRows(data);
    }).catch(() => {
      if (!controller.signal.aborted) setFailed(true);
    });
    return () => controller.abort();
  }, [id, attempt]);

  useEffect(() => () => request.current?.abort(), []);

  function reset() {
    setEditor(undefined);
    setRemoving(undefined);
    setError("");
  }

  function open(contact?: KinContact) {
    reset();
    if (contact) {
      const { id: pk, ...values } = contact;
      setEditor({ pk, values, locked: contact.is_primary });
    } else {
      const first = rows?.length === 0;
      setEditor({ values: { ...blank, is_primary: first }, locked: first });
    }
  }

  async function run(action: "copy" | "save" | "remove") {
    if (!canEdit || request.current || (action === "copy" && !canCopy)) return;
    const controller = new AbortController();
    request.current = controller;
    const { signal } = controller;
    setBusy(true);
    setError("");
    try {
      if (action === "copy" && editor) {
        const data = await fetchPersonalDetails(id, signal);
        if (signal.aborted) return;
        if (!data.emergency_contact_name && !data.emergency_contact_phone) {
          setError("No saved emergency contact to copy.");
          return;
        }
        setEditor({ ...editor, values: {
          ...editor.values, full_name: data.emergency_contact_name, phone: data.emergency_contact_phone,
        } });
        return;
      }
      if (action === "save" && editor) await saveKin(id, editor.pk, editor.values, signal);
      else if (action === "remove" && removing !== undefined) await removeKin(id, removing, signal);
      else return;
      if (signal.aborted) return;
      reset();
      setRows(undefined);
      setAttempt((n) => n + 1);
    } catch (cause) {
      if (signal.aborted) return;
      const status = (cause as { response?: { status?: number } })?.response?.status;
      if (status === 400) setError(firstError(cause));
      else {
        reset();
        setRows(undefined);
        setFailed(true);
      }
    } finally {
      request.current = null;
      if (!signal.aborted) setBusy(false);
    }
  }

  if (failed) return (
    <Card className="mt-4">
      <p role="alert">Next of kin unavailable. Reload to confirm the latest records.</p>
      <Button className={button} variant="secondary" onClick={() => {
        setFailed(false);
        setAttempt((n) => n + 1);
      }}>Reload</Button>
    </Card>
  );
  if (!rows) return <Skeleton className="mt-4 h-32 w-full" />;

  return (
    <Card className="mt-4 rounded-[10px] text-[0.9rem] shadow-none">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-[1.2rem] font-semibold">
          {editor ? (editor.pk ? "Edit next of kin" : "Add next of kin") : "Next of kin"}
        </h2>
        {canEdit && !editor && !removing && <Button className={button} onClick={() => open()}>Add next of kin</Button>}
      </header>
      {editor && canEdit ? (
        <form className="mt-4" autoComplete="off" onSubmit={(event) => {
          event.preventDefault();
          void run("save");
        }}>
          <fieldset disabled={busy} className="min-w-0 space-y-4">
            {canCopy && !editor.pk && !editor.values.full_name && !editor.values.phone && (
              <Button type="button" variant="secondary" className={button} onClick={() => run("copy")}>
                Same as emergency contact
              </Button>
            )}
            <div className="grid gap-4 font-medium sm:grid-cols-2 lg:grid-cols-3">
              {fields.map(([key, label, type, max, required]) => (
                <label className="min-w-0" key={key}>{label}
                  {!required && <span className="text-[0.85rem] font-normal text-muted"> (optional)</span>}
                  <Input type={type} required={required} maxLength={max} value={editor.values[key]}
                    className="mt-1 h-[48px] text-[0.9rem] font-normal"
                    onChange={(event) => setEditor({ ...editor, values: {
                      ...editor.values, [key]: event.target.value,
                    } })} />
                </label>
              ))}
            </div>
            <label className="flex items-center gap-2">
              <input type="checkbox" className="size-4" checked={editor.values.is_primary}
                disabled={editor.locked} onChange={(event) => setEditor({ ...editor, values: {
                  ...editor.values, is_primary: event.target.checked,
                } })} />
              Primary next of kin
            </label>
            {!editor.locked && editor.values.is_primary && (
              <p className="text-muted">The current primary contact will become a secondary contact.</p>
            )}
            <div className="flex flex-wrap justify-end gap-3 border-t border-line pt-4">
              <Button className={button} variant="secondary" type="button" onClick={reset}>Cancel</Button>
              <Button className={button} type="submit">{busy ? "Please wait…" : "Save contact"}</Button>
            </div>
          </fieldset>
        </form>
      ) : (
        <div className="mt-4 divide-y divide-line">
          {!rows.length && <p className="text-muted">No next of kin on file.</p>}
          {rows.map((row) => (
            <section key={row.id} className="py-4 first:pt-0 last:pb-0">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h3 className="font-semibold [overflow-wrap:anywhere]">
                  {row.full_name} · {row.relationship}
                  {row.is_primary && <span className="ml-3 text-[0.85rem] font-medium text-brand-800">Primary</span>}
                </h3>
                {canEdit && !removing && (
                  <div className="flex gap-2">
                    <Button className={button} variant="secondary" onClick={() => open(row)}>Edit</Button>
                    {(!row.is_primary || rows.length === 1) && (
                      <Button className={button} variant="secondary" onClick={() => setRemoving(row.id)}>Remove</Button>
                    )}
                  </div>
                )}
              </div>
              <dl className="mt-3 grid gap-4 [overflow-wrap:anywhere] sm:grid-cols-2 lg:grid-cols-4">
                {fields.slice(2).map(([key, label]) => row[key] && (
                  <div key={key}><dt className="mb-1 text-[0.85rem] text-muted">{label}</dt><dd>{row[key]}</dd></div>
                ))}
              </dl>
              {canEdit && removing === row.id && (
                <div className="mt-4 flex flex-wrap items-center gap-3">
                  <p>Remove this contact from the personnel file?</p>
                  <Button disabled={busy} variant="secondary" onClick={reset}>Cancel</Button>
                  <Button disabled={busy} onClick={() => run("remove")}>Confirm removal</Button>
                </div>
              )}
            </section>
          ))}
        </div>
      )}
      {error && <p role="alert" className="mt-3 text-red-700">{error}</p>}
    </Card>
  );
}
