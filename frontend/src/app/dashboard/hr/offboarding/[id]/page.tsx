"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CalendarDays, ChevronDown, Circle, CircleCheck, Download, FileText, Plus, ShieldCheck, Upload, Users } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button, buttonClass } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiClient } from "@/lib/api-client";
import { firstError } from "@/lib/errors";
import { formatDate, formatDateTime } from "@/lib/format";
import { downloadPrivateFile } from "@/lib/private-download";
import { useCan } from "@/lib/use-can";
import { endpoint, groups, type CaseDetail, type Employee, type Task } from "../types";

const tabs = ["Overview", "Checklist", "Documents", "Activity", "Clearance"] as const;
type Tab = typeof tabs[number];

function DetailRows({ rows }: { rows: [string, string][] }) {
  return (
    <dl className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] gap-x-3 gap-y-2 text-sm">
      {rows.map(([label, value]) => <div key={label} className="contents">
        <dt className="text-muted">{label}</dt><dd className="min-w-0 whitespace-pre-wrap break-words font-medium">{value}</dd>
      </div>)}
    </dl>
  );
}

const eventLabels: Record<string, string> = {
  opened: "Opened the exit case",
  task_updated: "Updated task details",
  task_completed: "Completed a task",
  task_reopened: "Reopened a task",
  document_added: "Added an exit document",
  hr_cleared: "Recorded final HR clearance",
  reopened: "Reopened the exit case",
  cancelled: "Cancelled the exit case",
};

export default function ExitCasePage() {
  const { id } = useParams<{ id: string }>();
  const { ready, can } = useCan();
  const allowed = can("people.manage_offboarding");
  const path = `${endpoint}${id}/`;
  const cache = useQueryClient();
  const [tab, setTab] = useState<Tab>("Overview");
  const [addingDocument, setAddingDocument] = useState(false);
  const [editing, setEditing] = useState<Task>();
  const [transition, setTransition] = useState<"open" | "completed" | "cancelled">();
  const [notice, setNotice] = useState("");
  const [downloadError, setDownloadError] = useState("");
  const uploadForm = useRef<HTMLFormElement>(null);
  const details = useQuery({
    queryKey: ["offboarding", "case", id],
    queryFn: async ({ signal }) => (await apiClient.get<CaseDetail>(path, { signal })).data,
    enabled: allowed,
  });
  const owners = useQuery({
    queryKey: ["offboarding", "owners"],
    queryFn: async ({ signal }) => (await apiClient.get<Employee[]>(endpoint + "owners/", { signal })).data,
    enabled: allowed && !!editing,
  });
  const save = useMutation({
    mutationFn: async ({ url, body, upload }: { url: string; body: object; upload?: boolean }) => {
      if (upload) await apiClient.post(path + url, body);
      else await apiClient.patch(path + url, body);
    },
    onSuccess: async (_, variables) => {
      if (variables.upload) {
        uploadForm.current?.reset();
        setAddingDocument(false);
      }
      setEditing(undefined);
      setTransition(undefined);
      setNotice("Changes saved.");
      await cache.invalidateQueries({ queryKey: ["offboarding"] });
    },
  });

  function change(url: string, body: object, upload = false) {
    setNotice("");
    save.mutate({ url, body, upload });
  }

  function saveTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editing) return;
    const form = new FormData(event.currentTarget);
    change(`tasks/${editing.id}/`, {
      owner: Number(form.get("owner")) || null, due_date: form.get("due_date") || null, notes: form.get("notes") || "",
    });
  }

  if (!ready || (allowed && details.isPending)) return <p role="status">Loading exit case…</p>;
  if (!allowed) return <p>You don’t have access to offboarding.</p>;
  const data = details.data;
  if (!data) return <p role="alert">Couldn’t load this exit case. <Link href="/dashboard/hr/offboarding">Back to exit cases</Link></p>;

  const locked = data.status !== "open";
  const finished = data.tasks.filter((task) => task.completed_at).length;
  const canClear = data.tasks.length > 0 && data.tasks.every((task) => !task.required || task.completed_at);
  const clearance = data.status === "completed" ? data.events.find((event) => event.action === "hr_cleared") : undefined;
  const transitionTitle = transition === "open" ? "Reopen exit case" : transition === "completed" ? "Record final HR clearance" : "Cancel exit case";

  const checklistPanel = (
    <Card className="min-w-0 p-4">
      <h2 className="mb-3 font-semibold">Exit checklist</h2>
      {Object.entries(groups).map(([group, label]) => {
        const tasks = data.tasks.filter((task) => task.group === group);
        const done = tasks.filter((task) => task.completed_at).length;
        const complete = tasks.length > 0 && done === tasks.length;
        const Icon = complete ? CircleCheck : Circle;
        return (
          <details key={group} className="group mb-2 rounded-control border border-line last:mb-0">
            <summary className="flex cursor-pointer list-none items-center gap-3 rounded-control bg-gray-100/60 px-3 py-2.5 text-sm font-semibold">
              <Icon size={17} className={complete ? "text-green-700" : "text-muted"} />
              <span className="flex-1">{label}</span>
              <Badge tone={complete ? "success" : "neutral"}>{done} of {tasks.length}</Badge>
              <ChevronDown size={15} className="text-muted transition-transform group-open:rotate-180" />
            </summary>
            {!tasks.length && <p className="px-3 py-2 text-xs text-muted">No tasks.</p>}
            <ul className="divide-y divide-line px-3">
              {tasks.map((task) => <li key={task.id} className="flex flex-wrap items-start justify-between gap-2 py-2">
                <div className="min-w-0 flex-1">
                  <label className="flex items-start gap-2 text-sm font-medium">
                    <input type="checkbox" checked={!!task.completed_at} disabled={locked || save.isPending}
                      onChange={(event) => change(`tasks/${task.id}/`, { completed: event.target.checked })} />
                    {task.title}{!task.required && <span className="text-xs text-muted">Optional</span>}
                  </label>
                  <p className="ml-5 mt-1 text-xs text-muted">{task.owner_name || "Unassigned"} · {task.due_date ? `Due ${formatDate(task.due_date)}` : "No deadline"}</p>
                  {task.notes && <p className="ml-5 mt-1 break-words whitespace-pre-wrap text-sm">{task.notes}</p>}
                  {task.completed_at && <p className="ml-5 mt-1 text-xs text-muted">Completed {formatDateTime(task.completed_at)}</p>}
                </div>
                {!locked && <Button size="sm" variant="secondary" aria-label={`Edit ${task.title}`} disabled={save.isPending}
                  onClick={() => { save.reset(); setEditing(task); }}>Edit</Button>}
              </li>)}
            </ul>
          </details>
        );
      })}

    </Card>
  );
  const documentsPanel = (
    <Card className="min-w-0 p-4">
      <header className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 font-semibold"><FileText size={16} /> Exit documents</h2>
        {!locked && !addingDocument && <Button size="sm" onClick={() => { save.reset(); setAddingDocument(true); }}><Plus size={15} /> Add document</Button>}
      </header>
      {!data.documents.length && <p className="text-sm text-muted">No documents uploaded.</p>}
      <ul className="divide-y divide-line">
        {data.documents.map((doc) => <li key={doc.id} className="flex items-center gap-3 py-2.5 text-sm">
          <FileText size={17} className="shrink-0 text-muted" />
          <div className="min-w-0 flex-1">
            <p className="break-words font-medium">{doc.original_name}</p>
            <p className="text-xs text-muted">{formatDate(doc.created_at)}</p>
          </div>
          <Button variant="ghost" size="sm" aria-label={`Download ${doc.original_name}`} onClick={() => {
            setDownloadError("");
            void downloadPrivateFile(`${path}documents/${doc.id}/download/`, doc.original_name)
              .catch(() => setDownloadError("Couldn’t download this document."));
          }}><Download size={15} /></Button>
        </li>)}
      </ul>
      {downloadError && <p role="alert" className="text-sm text-red-700">{downloadError}</p>}
      {!locked && addingDocument && <form ref={uploadForm} className="mt-3 space-y-2" onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const body = new FormData(form);
        change("documents/", body, true);
      }}>
        <label className="block text-sm">Choose exit document<Input type="file" name="file" required /></label>
        <div className="flex gap-2">
          <Button size="sm" type="submit" disabled={save.isPending}><Upload size={15} /> Upload document</Button>
          <Button size="sm" variant="secondary" disabled={save.isPending} onClick={() => { save.reset(); setAddingDocument(false); }}>Cancel</Button>
        </div>
      </form>}
    </Card>
  );
  const clearancePanel = (
    <Card className="min-w-0 p-4">
      <header className="mb-3 flex items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 font-semibold"><ShieldCheck size={17} /> Final HR clearance</h2>
        {clearance && <Badge tone="success">Cleared</Badge>}
      </header>
      {clearance && <DetailRows rows={[
        ["Cleared by", clearance.actor_name],
        ["Cleared on", formatDateTime(clearance.created_at)],
        ["Remarks", clearance.note || "–"],
      ]} />}
      {data.status === "completed" && !clearance && <p className="text-sm text-muted">This case was completed before clearance history was available.</p>}
      {data.status === "cancelled" && <p className="text-sm text-muted">This case was cancelled.</p>}
      {!locked && <p className="text-sm text-muted">{canClear ? "All required tasks are complete. HR can record final clearance." : "Complete all required tasks before recording clearance."}</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        {!locked && <><Button size="sm" disabled={!canClear || save.isPending} onClick={() => { save.reset(); setTransition("completed"); }}>Record clearance</Button>
          <Button size="sm" variant="secondary" disabled={save.isPending} onClick={() => { save.reset(); setTransition("cancelled"); }}>Cancel case</Button></>}
        {data.status === "completed" && <Button size="sm" variant="secondary" disabled={save.isPending} onClick={() => { save.reset(); setTransition("open"); }}>Reopen case</Button>}
      </div>
    </Card>
  );
  const activityPanel = (
    <Card>
      <h2 className="mb-2 font-semibold">Case activity</h2>
      {!data.events.length && <p className="text-sm text-muted">No recorded activity.</p>}
      <ol className="max-h-80 overflow-y-auto divide-y divide-line">
        {data.events.map((event) => <li key={event.id} className="py-2 text-sm">
          <p className="font-medium">{eventLabels[event.action] ?? event.action}{event.task_title && ` · ${event.task_title}`}</p>
          <p className="text-xs text-muted">{event.actor_name} · {formatDateTime(event.created_at)}</p>
          {event.note && <p className="mt-1 break-words whitespace-pre-wrap">{event.note}</p>}
        </li>)}
      </ol>
    </Card>
  );
  const percent = data.tasks.length ? Math.round(100 * finished / data.tasks.length) : 0;

  return (
    <div className="min-w-0 space-y-4">
      <Link href="/dashboard/hr/offboarding" className={buttonClass("ghost", "sm")}><ArrowLeft size={16} /> Back to exit cases</Link>
      <PageHeader title={data.employee_name} description={data.template_name}
        actions={<StatusBadge status={locked ? data.status : "in_progress"} />} />
      <nav aria-label="Exit case views" className="flex flex-wrap gap-2 border-b border-line pb-2">
        {tabs.map((item) => (
          <Button key={item} size="sm" variant={tab === item ? "primary" : "secondary"}
            aria-current={tab === item ? "page" : undefined} onClick={() => setTab(item)}>{item}</Button>
        ))}
      </nav>
      {notice && <p role="status" className="text-sm text-green-800">{notice}</p>}
      {save.isError && !editing && !transition && <p role="alert" className="text-sm text-red-700">{firstError(save.error)}</p>}
      {tab === "Overview" && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-[1.1fr_1.1fr_0.95fr]">
            <Card className="min-w-0 p-4">
              <h2 className="mb-3 flex items-center gap-2 font-semibold"><Users size={17} /> Employee details</h2>
              <DetailRows rows={[
                ["Employee ID", data.employee_id], ["Department", data.department || "Unassigned"],
                ["Position", data.job_title || "–"], ["Reporting to", data.supervisor_name || "–"],
              ]} />
            </Card>
            <Card className="min-w-0 p-4">
              <h2 className="mb-3 flex items-center gap-2 font-semibold"><CalendarDays size={17} /> Exit information</h2>
              <DetailRows rows={[
                ["Exit reason", data.reason || "No reason recorded"], ["Last working day", formatDate(data.last_working_day)],
                ["Case created", formatDateTime(data.created_at)],
              ]} />
            </Card>
            <Card className="min-w-0 p-4">
              <h2 className="mb-3 font-semibold">Checklist progress</h2>
              <div className="flex justify-between gap-2 text-sm font-semibold"><p>{finished} of {data.tasks.length} complete</p><p>{percent}%</p></div>
              <progress aria-label="Checklist progress" value={finished} max={data.tasks.length || 1} className="mt-2 h-2 w-full overflow-hidden rounded-full accent-emerald-600" />
            </Card>
          </div>
          <div className="grid items-start gap-3 xl:grid-cols-[minmax(0,1.75fr)_minmax(0,1fr)]">
            {checklistPanel}
            <div className="min-w-0 space-y-3">{documentsPanel}{clearancePanel}</div>
          </div>
        </>
      )}
      {tab === "Checklist" && checklistPanel}
      {tab === "Documents" && documentsPanel}
      {tab === "Activity" && activityPanel}
      {tab === "Clearance" && clearancePanel}
      {editing && <Modal title={`Edit ${editing.title}`} onClose={() => { if (!save.isPending) setEditing(undefined); }}>
        <form className="space-y-4" onSubmit={saveTask}>
          <div><label className="block text-sm" htmlFor="exit-task-owner">Owner</label>
            <Select id="exit-task-owner" name="owner" key={owners.isSuccess ? "loaded" : "loading"} defaultValue={editing.owner ?? ""} disabled={!owners.isSuccess}>
              <option value="">Unassigned</option>{owners.data?.map((owner) => <option key={owner.id} value={owner.id}>{owner.name} ({owner.employee_id})</option>)}
            </Select>
            {owners.isError && <Button size="sm" onClick={() => void owners.refetch()}>Retry loading owners</Button>}
          </div>
          <label className="block text-sm">Deadline<Input name="due_date" type="date" defaultValue={editing.due_date ?? ""} /></label>
          <label className="block text-sm">Notes<Textarea name="notes" maxLength={2000} rows={4} defaultValue={editing.notes} /></label>
          {save.isError && <p role="alert" className="text-sm text-red-700">{firstError(save.error)}</p>}
          <Button type="submit" disabled={save.isPending || !owners.isSuccess}>Save task</Button>
        </form>
      </Modal>}
      {transition && <Modal title={transitionTitle} onClose={() => { if (!save.isPending) setTransition(undefined); }}>
        <form className="space-y-4" onSubmit={(event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          change("transition/", { status: transition, note: String(form.get("note") ?? "").trim() });
        }}>
          <p className="text-sm text-muted">{transition === "open" ? "This will allow edits to the case again." : "This will lock the case. Its records and history will remain available."}</p>
          <label className="block text-sm">{transition === "open" ? "Reason for reopening" : "Note (optional)"}<Textarea name="note" maxLength={1000} required={transition === "open"} /></label>
          {save.isError && <p role="alert" className="text-sm text-red-700">{firstError(save.error)}</p>}
          <Button type="submit" disabled={save.isPending}>{transitionTitle}</Button>
        </form>
      </Modal>}
    </div>
  );
}
