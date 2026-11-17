"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Eye, EyeOff, Pencil, Trash2 } from "lucide-react";
import { fetchMe } from "@/lib/auth";
import { apiErrorText, fetchTechnicalRecord } from "@/lib/projects-api";
import {
  acceptHandover,
  createHandover,
  deleteAccess,
  fetchAccesses,
  fetchHandover,
  handOverAccesses,
  returnHandover,
  revealPassword,
  saveAccess,
  submitHandover,
  updateHandover,
} from "@/lib/handover-api";
import { PersonSelect } from "@/components/team-pickers";
import { TechnicalRecordPanel } from "@/components/technical-record-panel";
import { Modal } from "@/components/ui/modal";
import { Button } from "@/components/ui/button";
import { Check, Circle, ListChecks, Lock, ShieldCheck } from "lucide-react";
import type { ProjectAccess, ProjectHandover } from "@/lib/types";

const CARD = "rounded-card border border-line bg-surface p-5 text-sm";
const INPUT = "mt-1 w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900";
const BTN = "rounded-md bg-gray-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-gray-800 disabled:opacity-50";
const BTN_LIGHT = "rounded-md border border-gray-300 px-3 py-1.5 text-xs text-gray-700 hover:bg-gray-50 disabled:opacity-50";

const ACCESS_TYPES: Record<string, string> = {
  hosting_panel: "Hosting panel",
  ssh: "Server / SSH",
  database: "Database",
  repository: "Code repository",
  domain: "Domain / DNS",
  third_party: "Third-party service",
  application: "Production site",
  staging: "Staging site",
  email_gateway: "Email gateway",
  sms_gateway: "SMS gateway",
  deployment: "Deployment & docs",
  other: "Other",
};

const RECEIVED_VIA: Record<string, string> = {
  email: "Email",
  chat: "Chat",
  in_person: "In person",
  password_manager: "Password manager",
  other: "Other",
};

const STATUS: Record<string, { label: string; style: string }> = {
  draft: { label: "Draft", style: "bg-gray-100 text-gray-700" },
  handed_over: { label: "Waiting for acceptance", style: "bg-amber-100 text-amber-800" },
  returned: { label: "Sent back", style: "bg-red-100 text-red-700" },
  accepted: { label: "Accepted", style: "bg-green-100 text-green-700" },
};

const CHECKS: [keyof ProjectHandover, string][] = [
  ["access_received", "Access details"],
  ["source_code_received", "Source code"],
  ["database_received", "Database / backup"],
  ["documentation_received", "Documentation"],
];

function fmtDate(s: string | null) {
  return s ? new Date(s).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "—";
}

function DraftForm({ handover, onChanged }: { handover: ProjectHandover; onChanged: () => void }) {
  const [receiver, setReceiver] = useState(handover.received_by ? String(handover.received_by) : "");
  const [date, setDate] = useState(handover.handover_date ?? new Date().toISOString().slice(0, 10));
  const [notes, setNotes] = useState(handover.notes);
  const [checks, setChecks] = useState<Record<string, boolean>>(
    Object.fromEntries(CHECKS.map(([k]) => [k, Boolean(handover[k])])),
  );

  const payload = () => ({
    received_by: receiver ? Number(receiver) : null,
    handover_date: date || null,
    notes,
    ...checks,
  });

  const save = useMutation({ mutationFn: () => updateHandover(handover.id, payload()), onSuccess: onChanged });
  const send = useMutation({
    mutationFn: async () => {
      await updateHandover(handover.id, payload());
      return submitHandover(handover.id);
    },
    onSuccess: onChanged,
  });
  const error = send.error ?? save.error;

  return (
    <div className="space-y-4">
      {handover.status === "returned" && handover.return_note && (
        <div className="rounded-md border border-red-200 bg-red-50 p-3 text-red-800">
          <p className="font-medium">Sent back by {handover.received_by_name || "the receiver"}</p>
          <p className="mt-1 whitespace-pre-wrap">{handover.return_note}</p>
        </div>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <label>
          <span className="text-gray-600">Handing over to</span>
          <PersonSelect value={receiver} onChange={setReceiver} emptyLabel="Select a person" />
        </label>
        <label>
          <span className="text-gray-600">Handover date</span>
          <input type="date" value={date} onChange={(e) => setDate(e.target.value)} className={INPUT} />
        </label>
      </div>
      <div>
        <p className="text-gray-600">What is included</p>
        <div className="mt-2 grid gap-2 sm:grid-cols-2">
          {CHECKS.map(([key, label]) => (
            <label key={key} className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={checks[key]}
                onChange={(e) => setChecks({ ...checks, [key]: e.target.checked })}
              />
              {label}
            </label>
          ))}
        </div>
      </div>
      <label className="block">
        <span className="text-gray-600">Notes</span>
        <textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} className={INPUT} />
        <span className="mt-1 block text-xs text-gray-500">Do not write passwords here. Add them to an access entry on the Access tab.</span>
      </label>
      {error && <p className="text-xs text-red-600">{apiErrorText(error)}</p>}
      <div className="flex gap-2">
        <button type="button" className={BTN_LIGHT} disabled={save.isPending || send.isPending} onClick={() => save.mutate()}>
          {save.isPending ? "Saving…" : "Save draft"}
        </button>
        <button type="button" className={BTN} disabled={!receiver || send.isPending || save.isPending} onClick={() => send.mutate()}>
          {send.isPending ? "Sending…" : "Hand over"}
        </button>
      </div>
    </div>
  );
}

function SentView({ handover, isReceiver, onChanged }: { handover: ProjectHandover; isReceiver: boolean; onChanged: () => void }) {
  const [tested, setTested] = useState(false);
  const [returning, setReturning] = useState(false);
  const [note, setNote] = useState("");
  const accept = useMutation({ mutationFn: () => acceptHandover(handover.id), onSuccess: onChanged });
  const back = useMutation({ mutationFn: () => returnHandover(handover.id, note), onSuccess: onChanged });
  const error = accept.error ?? back.error;

  return (
    <div className="space-y-4">
      <dl className="grid gap-4 sm:grid-cols-3">
        <div>
          <dt className="text-gray-500">From</dt>
          <dd className="font-medium text-gray-900">{handover.from_user_name || "—"}</dd>
        </div>
        <div>
          <dt className="text-gray-500">To</dt>
          <dd className="font-medium text-gray-900">{handover.received_by_name || "—"}</dd>
        </div>
        <div>
          <dt className="text-gray-500">{handover.status === "accepted" ? "Accepted" : "Handed over"}</dt>
          <dd className="font-medium text-gray-900">
            {fmtDate(handover.status === "accepted" ? handover.accepted_at : handover.handed_over_at)}
          </dd>
        </div>
      </dl>
      <ul className="grid gap-1 sm:grid-cols-2">
        {CHECKS.map(([key, label]) => (
          <li key={key} className={handover[key] ? "text-gray-900" : "text-gray-400"}>
            {handover[key] ? "✓" : "–"} {label}
          </li>
        ))}
      </ul>
      {handover.notes && <p className="whitespace-pre-wrap text-gray-700">{handover.notes}</p>}

      {handover.status === "handed_over" && !isReceiver && (
        <p className="text-gray-500">Waiting for {handover.received_by_name || "the receiver"} to review and accept.</p>
      )}

      {handover.status === "handed_over" && isReceiver && (
        <div className="space-y-3 rounded-md border border-gray-200 bg-gray-50 p-4">
          <p className="text-gray-700">
            Check the access entries on the Access tab. Reveal each password, log in, and confirm it works before accepting.
          </p>
          {returning ? (
            <>
              <textarea
                rows={3}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                className={INPUT}
                placeholder="What is missing or not working? e.g. no database dump"
              />
              <div className="flex gap-2">
                <button type="button" className={BTN} disabled={!note.trim() || back.isPending} onClick={() => back.mutate()}>
                  {back.isPending ? "Sending…" : "Send back"}
                </button>
                <button type="button" className={BTN_LIGHT} onClick={() => setReturning(false)}>
                  Cancel
                </button>
              </div>
            </>
          ) : (
            <>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={tested} onChange={(e) => setTested(e.target.checked)} />I tested the access and it works
              </label>
              <div className="flex gap-2">
                <button type="button" className={BTN} disabled={!tested || accept.isPending} onClick={() => accept.mutate()}>
                  {accept.isPending ? "Accepting…" : "Accept handover"}
                </button>
                <button type="button" className={BTN_LIGHT} onClick={() => setReturning(true)}>
                  Send back…
                </button>
              </div>
            </>
          )}
          {error && <p className="text-xs text-red-600">{apiErrorText(error)}</p>}
        </div>
      )}
    </div>
  );
}

function AccessForm({
  projectId,
  access,
  preset,
  onDone,
}: {
  projectId: number;
  access: ProjectAccess | null;
  preset?: { access_type: string; label: string } | null;
  onDone: () => void;
}) {
  const qc = useQueryClient();
  const [f, setF] = useState({
    access_type: access?.access_type ?? preset?.access_type ?? "hosting_panel",
    label: access?.label ?? preset?.label ?? "",
    url: access?.url ?? "",
    host: access?.host ?? "",
    username: access?.username ?? "",
    password: "",
    clear_password: false,
    received_from: access?.received_from ?? "",
    received_via: access?.received_via ?? "",
    received_on: access?.received_on ?? "",
    notes: access?.notes ?? "",
  });
  const set = (k: string, v: string | boolean) => setF({ ...f, [k]: v });

  const save = useMutation({
    mutationFn: () => {
      const payload: Record<string, unknown> = {
        access_type: f.access_type,
        label: f.label,
        url: f.url,
        host: f.host,
        username: f.username,
        received_from: f.received_from,
        received_via: f.received_via,
        received_on: f.received_on || null,
        notes: f.notes,
      };
      if (f.password) payload.password = f.password;
      if (f.clear_password) payload.clear_password = true;
      return saveAccess(projectId, access?.id ?? null, payload);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["project-access", projectId] });
      onDone();
    },
  });

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
      className="space-y-3"
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <label>
          <span className="text-gray-600">Type</span>
          <select value={f.access_type} onChange={(e) => set("access_type", e.target.value)} className={INPUT}>
            {Object.entries(ACCESS_TYPES).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span className="text-gray-600">Name</span>
          <input required value={f.label} onChange={(e) => set("label", e.target.value)} className={INPUT} placeholder="e.g. CyberPanel" />
        </label>
        <label className="sm:col-span-2">
          <span className="text-gray-600">URL</span>
          <input type="url" value={f.url} onChange={(e) => set("url", e.target.value)} className={INPUT} placeholder="https://…" />
        </label>
        <label>
          <span className="text-gray-600">Host / IP</span>
          <input value={f.host} onChange={(e) => set("host", e.target.value)} className={INPUT} placeholder="Server name, IP or hostname" />
        </label>
        <label>
          <span className="text-gray-600">Username</span>
          <input value={f.username} onChange={(e) => set("username", e.target.value)} className={INPUT} autoComplete="off" />
        </label>
        <label>
          <span className="text-gray-600">Password</span>
          <input
            type="password"
            value={f.password}
            onChange={(e) => set("password", e.target.value)}
            className={INPUT}
            autoComplete="new-password"
            placeholder={access?.has_secret ? "Leave blank to keep the current one" : ""}
          />
        </label>
      </div>
      {access?.has_secret && (
        <label className="flex items-center gap-2 text-gray-700">
          <input type="checkbox" checked={f.clear_password} onChange={(e) => set("clear_password", e.target.checked)} />
          Remove the stored password
        </label>
      )}
      <p className="text-xs text-gray-500">
        Passwords are stored encrypted. They are never shown in lists, and every time one is viewed it is logged.
      </p>
      <div className="grid gap-3 sm:grid-cols-3">
        <label>
          <span className="text-gray-600">Received from</span>
          <input value={f.received_from} onChange={(e) => set("received_from", e.target.value)} className={INPUT} />
        </label>
        <label>
          <span className="text-gray-600">Received via</span>
          <select value={f.received_via} onChange={(e) => set("received_via", e.target.value)} className={INPUT}>
            <option value="">Not set</option>
            {Object.entries(RECEIVED_VIA).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span className="text-gray-600">Received on</span>
          <input type="date" value={f.received_on} onChange={(e) => set("received_on", e.target.value)} className={INPUT} />
        </label>
      </div>
      <label className="block">
        <span className="text-gray-600">Notes</span>
        <textarea rows={2} value={f.notes} onChange={(e) => set("notes", e.target.value)} className={INPUT} />
      </label>
      {save.isError && <p className="text-xs text-red-600">{apiErrorText(save.error)}</p>}
      <div className="flex gap-2">
        <button type="submit" className={BTN} disabled={save.isPending}>
          {save.isPending ? "Saving…" : "Save access"}
        </button>
        <button type="button" className={BTN_LIGHT} onClick={onDone}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function AccessRow({
  access,
  selected,
  onToggle,
  onEdit,
  onDelete,
}: {
  access: ProjectAccess;
  selected: boolean;
  onToggle: () => void;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const [secret, setSecret] = useState<string | null>(null);
  const [msg, setMsg] = useState("");
  const qc = useQueryClient();
  const verify = useMutation({
    mutationFn: () => saveAccess(access.project, access.id, { verified_on: new Date().toISOString().slice(0, 10) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["project-access", access.project] }),
  });
  const reveal = useMutation({
    mutationFn: () => revealPassword(access.id),
    onSuccess: (d) => {
      setMsg("");
      setSecret(d.password);
    },
    onError: (e) => setMsg(apiErrorText(e)),
  });

  useEffect(() => {
    if (secret === null) return;
    const t = setTimeout(() => setSecret(null), 30000);
    return () => clearTimeout(t);
  }, [secret]);

  function copy() {
    if (secret === null) return;
    navigator.clipboard
      .writeText(secret)
      .then(() => setMsg("Copied"))
      .catch(() => setMsg("Could not copy. Select and copy it by hand."));
  }

  return (
    <li className="py-3 transition-colors hover:bg-gray-50/60">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 gap-3">
          <input
            type="checkbox"
            className="mt-1 h-4 w-4"
            checked={selected}
            onChange={onToggle}
            aria-label={`Select ${access.label} for handover`}
          />
          <div className="min-w-0">
          <p className="font-medium text-gray-900">
            {access.label} <span className="ml-1 rounded-full bg-gray-100 px-2 py-0.5 text-xs font-normal text-gray-600">{ACCESS_TYPES[access.access_type] ?? access.access_type}</span>
          </p>
          {access.url && (
            <a href={access.url} target="_blank" rel="noopener noreferrer" className="break-all text-blue-600 hover:underline">
              {access.url}
            </a>
          )}
          {access.host && <p className="text-gray-600">Host: {access.host}</p>}
          <p className="text-gray-600">
            {access.username ? `User: ${access.username}` : "No username"}
            {access.received_from ? ` · from ${access.received_from}` : ""}
            {access.received_via ? ` by ${RECEIVED_VIA[access.received_via] ?? access.received_via}` : ""}
            {access.received_on ? ` on ${fmtDate(access.received_on)}` : ""}
          </p>
          <p className="text-xs text-gray-500">
            {access.verified_on ? `Verified ${fmtDate(access.verified_on)}` : "Not verified yet"}
            {" · "}
            <button type="button" onClick={() => verify.mutate()} disabled={verify.isPending} className="text-blue-600 hover:underline">
              Mark verified today
            </button>
          </p>
          {access.in_handover && access.handed_over_at && (
            <p className="text-xs text-green-700">
              Handed over{access.handed_over_to_name ? ` to ${access.handed_over_to_name}` : ""} on {fmtDate(access.handed_over_at)}
            </p>
          )}
          {access.notes && <p className="mt-1 whitespace-pre-wrap text-gray-700">{access.notes}</p>}
          </div>
        </div>
        <div className="flex items-center gap-1">
          <button type="button" aria-label={`Edit ${access.label}`} onClick={onEdit} className="rounded p-1 text-gray-500 hover:bg-gray-100">
            <Pencil className="h-4 w-4" />
          </button>
          <button type="button" aria-label={`Delete ${access.label}`} onClick={onDelete} className="rounded p-1 text-gray-500 hover:bg-gray-100 hover:text-red-600">
            <Trash2 className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-2">
        {access.has_secret ? (
          secret === null ? (
            <button type="button" className={BTN_LIGHT} disabled={reveal.isPending} onClick={() => reveal.mutate()}>
              <span className="inline-flex items-center gap-1">
                <Eye className="h-3.5 w-3.5" /> {reveal.isPending ? "Checking…" : "Reveal password"}
              </span>
            </button>
          ) : (
            <>
              <code className="select-all rounded bg-gray-100 px-2 py-1 text-sm text-gray-900">{secret}</code>
              <button type="button" className={BTN_LIGHT} onClick={copy}>
                <span className="inline-flex items-center gap-1">
                  <Copy className="h-3.5 w-3.5" /> Copy
                </span>
              </button>
              <button type="button" className={BTN_LIGHT} onClick={() => setSecret(null)}>
                <span className="inline-flex items-center gap-1">
                  <EyeOff className="h-3.5 w-3.5" /> Hide
                </span>
              </button>
              <span className="text-xs text-gray-500">Hides itself after 30 seconds</span>
            </>
          )
        ) : (
          <span className="text-xs text-gray-400">No password stored</span>
        )}
        {msg && <span className="text-xs text-gray-600">{msg}</span>}
      </div>
    </li>
  );
}

function SummaryTile({
  icon: Icon,
  title,
  children,
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="rounded-card border border-line p-3 transition-colors hover:bg-gray-50">
      <div className="mb-1 flex items-center gap-2 text-[14px] text-muted">
        <Icon className="h-4 w-4" />
        {title}
      </div>
      {children}
    </div>
  );
}

function HandoverSummary({
  credentials,
  accesses,
  handover,
}: {
  credentials: string;
  accesses: ProjectAccess[] | undefined;
  handover: ProjectHandover | null | undefined;
}) {
  const list = accesses ?? [];
  const withSecret = list.filter((a) => a.has_secret).length;
  const verified = list.filter((a) => a.verified_on).length;
  const done = handover ? CHECKS.filter(([k]) => Boolean(handover[k])).length : 0;
  const badge = handover ? STATUS[handover.status] : null;
  return (
    <div className="mb-4 grid gap-3 md:grid-cols-3">
      <SummaryTile icon={Lock} title="Credentials reference">
        <p className={credentials ? "font-medium text-ink" : "text-gray-400"}>{credentials || "Not set"}</p>
        <p className="text-xs text-gray-500">Where the logins are kept</p>
      </SummaryTile>
      <SummaryTile icon={ListChecks} title="Access records">
        <p className="text-[20px] font-bold leading-tight text-ink">{list.length}</p>
        <p className="text-xs text-gray-500">
          {withSecret} with password · {verified} verified
        </p>
      </SummaryTile>
      <SummaryTile icon={Check} title="Handover checklist">
        {handover ? (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <span className={done === CHECKS.length ? "font-medium text-green-700" : "font-medium text-ink"}>
                {done} of {CHECKS.length} completed
              </span>
              {badge && <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${badge.style}`}>{badge.label}</span>}
            </div>
            <ul className="mt-1 grid grid-cols-2 gap-x-3 text-xs">
              {CHECKS.map(([key, label]) => (
                <li key={key} className={`flex items-center gap-1 ${handover[key] ? "text-gray-900" : "text-gray-400"}`}>
                  {handover[key] ? <Check className="h-3 w-3 text-green-600" /> : <Circle className="h-3 w-3" />}
                  {label}
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="text-gray-400">No handover started. Start one on the Handover tab.</p>
        )}
      </SummaryTile>
    </div>
  );
}

export function AccessPanel({ projectId }: { projectId: number }) {
  const qc = useQueryClient();
  const [editing, setEditing] = useState<ProjectAccess | "new" | null>(null);
  const [preset, setPreset] = useState<{ access_type: string; label: string } | null>(null);
  const [selected, setSelected] = useState<number[]>([]);
  const [recipient, setRecipient] = useState("");

  const { data: accesses, isLoading, isError } = useQuery({
    queryKey: ["project-access", projectId],
    queryFn: () => fetchAccesses(projectId),
    retry: false,
  });

  const { data: technical } = useQuery({
    queryKey: ["project-technical", projectId],
    queryFn: () => fetchTechnicalRecord(projectId),
    retry: false,
  });
  const { data: handoverRecord } = useQuery({
    queryKey: ["project-handover", projectId],
    queryFn: () => fetchHandover(projectId),
    retry: false,
  });

  const remove = useMutation({
    mutationFn: (id: number) => deleteAccess(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["project-access", projectId] }),
  });

  const allIds = accesses?.map((a) => a.id) ?? [];
  const chosen = selected.filter((id) => allIds.includes(id));
  const toggle = (id: number) => setSelected((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]));
  const handOver = useMutation({
    mutationFn: () => handOverAccesses(projectId, chosen, recipient ? Number(recipient) : null),
    onSuccess: () => {
      setSelected([]);
      qc.invalidateQueries({ queryKey: ["project-access", projectId] });
    },
  });

  return (
    <div className={CARD}>
      <div className="mb-6">
        <TechnicalRecordPanel projectId={projectId} embedded />
      </div>
      <div className="border-t border-line pt-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="flex items-center gap-2 text-[17px] font-semibold text-ink">
          <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          Access &amp; Handover
        </h3>
        {editing === null && (
          <Button variant="info" onClick={() => setEditing("new")}>
            Add access
          </Button>
        )}
      </div>
      <p className="mb-3 text-gray-500">
        Everything needed to run this system. Tick what is being handed over, then press Hand over selected.
      </p>
      <HandoverSummary
        credentials={technical?.credentials_reference ?? ""}
        accesses={accesses}
        handover={handoverRecord}
      />
      {editing !== null && (
        <Modal
          title={editing === "new" ? "Add access" : `Edit ${editing.label}`}
          size="lg"
          onClose={() => {
            setEditing(null);
            setPreset(null);
          }}
        >
          <AccessForm
            key={editing === "new" ? `new-${preset?.access_type ?? ""}` : editing.id}
            projectId={projectId}
            access={editing === "new" ? null : editing}
            preset={editing === "new" ? preset : null}
            onDone={() => {
              setEditing(null);
              setPreset(null);
            }}
          />
        </Modal>
      )}
      {isLoading && <p className="text-gray-400">Loading…</p>}
      {isError && <p className="text-red-600">Could not load the access entries.</p>}
      {accesses && accesses.length === 0 && editing === null && <p className="text-gray-400">No access recorded yet.</p>}
      {remove.isError && <p className="text-xs text-red-600">{apiErrorText(remove.error)}</p>}
      {accesses && accesses.length > 0 && (
        <div className="mb-2 flex flex-wrap items-center gap-3 rounded-md border border-gray-200 bg-gray-50 px-3 py-2">
          <label className="flex items-center gap-2 text-gray-700">
            <input
              type="checkbox"
              checked={allIds.length > 0 && chosen.length === allIds.length}
              onChange={(e) => setSelected(e.target.checked ? allIds : [])}
            />
            Select all
          </label>
          <span className="text-xs text-gray-500">{chosen.length} selected</span>
          {chosen.length > 0 && (
            <>
              <div className="w-52">
                <PersonSelect value={recipient} onChange={setRecipient} emptyLabel="Handover receiver" />
              </div>
              <button type="button" className={BTN} disabled={handOver.isPending} onClick={() => handOver.mutate()}>
                {handOver.isPending ? "Handing over…" : "Hand over selected"}
              </button>
            </>
          )}
          {handOver.isError && <span className="text-xs text-red-600">{apiErrorText(handOver.error)}</span>}
        </div>
      )}
      <ul className="divide-y divide-line">
        {accesses?.map((a) => (
          <AccessRow
            key={a.id}
            access={a}
            selected={chosen.includes(a.id)}
            onToggle={() => toggle(a.id)}
            onEdit={() => setEditing(a)}
            onDelete={() => {
              if (window.confirm(`Delete the access entry "${a.label}"? The stored password is deleted with it.`)) remove.mutate(a.id);
            }}
          />
        ))}
      </ul>
      </div>
    </div>
  );
}

export function HandoverPanel({ projectId }: { projectId: number }) {
  const qc = useQueryClient();

  const { data: me } = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const meId = (me as { id?: number } | undefined)?.id;

  const { data: handover, isLoading, isError } = useQuery({
    queryKey: ["project-handover", projectId],
    queryFn: () => fetchHandover(projectId),
    retry: false,
  });
  const { data: accesses } = useQuery({
    queryKey: ["project-access", projectId],
    queryFn: () => fetchAccesses(projectId),
    retry: false,
  });

  const changed = () => {
    qc.invalidateQueries({ queryKey: ["project-handover", projectId] });
    qc.invalidateQueries({ queryKey: ["project-access", projectId] });
    qc.invalidateQueries({ queryKey: ["project", projectId] });
    qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
  };

  const start = useMutation({ mutationFn: () => createHandover(projectId), onSuccess: changed });

  const isReceiver = meId === undefined || (handover ? meId === handover.received_by : false);
  const badge = handover ? STATUS[handover.status] : null;
  const included = accesses?.filter((a) => a.in_handover) ?? [];

  return (
    <div className={CARD}>
      <div className="mb-3 flex items-center gap-2">
        <h2 className="font-semibold text-gray-900">Handover</h2>
        {badge && <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${badge.style}`}>{badge.label}</span>}
      </div>
      {isLoading && <p className="text-gray-400">Loading…</p>}
      {isError && <p className="text-red-600">Could not load the handover.</p>}
      {!isLoading && !isError && !handover && (
        <div>
          <p className="mb-3 text-gray-500">No handover recorded. Start one when you are passing this system to someone.</p>
          <button type="button" className={BTN} disabled={start.isPending} onClick={() => start.mutate()}>
            {start.isPending ? "Starting…" : "Start handover"}
          </button>
          {start.isError && <p className="mt-2 text-xs text-red-600">{apiErrorText(start.error)}</p>}
        </div>
      )}
      {handover && (handover.status === "draft" || handover.status === "returned") && (
        <DraftForm key={`${handover.id}-${handover.status}`} handover={handover} onChanged={changed} />
      )}
      {handover && (handover.status === "handed_over" || handover.status === "accepted") && (
        <SentView key={`${handover.id}-${handover.status}`} handover={handover} isReceiver={isReceiver} onChanged={changed} />
      )}

      <div className="mt-6 border-t border-line pt-4">
        <h3 className="mb-2 text-gray-700">Access included in this handover</h3>
        {included.length === 0 ? (
          <p className="text-gray-400">Nothing ticked yet. Tick entries on the Access tab and press Hand over selected.</p>
        ) : (
          <ul className="divide-y divide-line">
            {included.map((a) => (
              <li key={a.id} className="py-2">
                <span className="font-medium text-gray-900">{a.label}</span>{" "}
                <span className="text-xs text-gray-500">{ACCESS_TYPES[a.access_type] ?? a.access_type}</span>
                <p className="text-xs text-green-700">
                  Handed over{a.handed_over_to_name ? ` to ${a.handed_over_to_name}` : ""}
                  {a.handed_over_at ? ` on ${fmtDate(a.handed_over_at)}` : ""}
                </p>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
