"use client";

import { useState, type FormEvent, type ReactNode } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { firstError } from "@/lib/errors";
import {
  APPLICANT_STAGES, fetchRecruitmentDepartments, fetchVacancyOptions, saveApplicant, saveVacancy, VACANCY_STATUSES,
  type Applicant, type ApplicantStage, type Vacancy, type VacancyStatus,
} from "@/lib/recruitment-api";

export const vacancyOptionsKey = ["recruitment", "vacancy-options"];

function EditorModal({ title, label, pending, error, onClose, onSubmit, children }: {
  title: string; label: string; pending: boolean; error: unknown;
  onClose: () => void; onSubmit: () => void; children: ReactNode;
}) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!pending) onSubmit();
  }

  return (
    <Modal title={title} onClose={() => { if (!pending) onClose(); }}>
      <form className="space-y-4" onSubmit={submit}>
        {children}
        {error != null && <p role="alert" className="text-sm text-red-700">{firstError(error)}</p>}
        <div className="flex flex-wrap justify-end gap-2 border-t border-line pt-4">
          <Button variant="secondary" disabled={pending} onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={pending}>{pending ? "Saving…" : label}</Button>
        </div>
      </form>
    </Modal>
  );
}

export function VacancyEditor({ item, onClose, onSaved }: {
  item?: Vacancy; onClose: () => void; onSaved: (name: string) => void;
}) {
  const [title, setTitle] = useState(item?.title ?? "");
  const [department, setDepartment] = useState(item?.department ? String(item.department) : "");
  const [description, setDescription] = useState(item?.description ?? "");
  const [date, setDate] = useState(item?.closes_on ?? "");
  const [status, setStatus] = useState<VacancyStatus>(item?.status ?? "open");
  const departments = useQuery({
    queryKey: ["recruitment", "departments"],
    queryFn: ({ signal }) => fetchRecruitmentDepartments(signal),
  });
  const save = useMutation({
    mutationFn: () => saveVacancy(item?.id, {
      title: title.trim(), department: department ? Number(department) : null,
      description: description.trim(), closes_on: date || null, status,
    }),
    meta: { silent: true },
    onSuccess: () => onSaved(title.trim()),
  });

  return (
    <EditorModal title={item ? "Edit vacancy" : "Add vacancy"} label="Save vacancy"
      pending={save.isPending} error={save.error} onClose={onClose} onSubmit={() => { if (title.trim()) save.mutate(); }}>
      <Field label="Role title">
        <Input aria-label="Role title" required maxLength={150} value={title} onChange={(event) => setTitle(event.target.value)} />
      </Field>
      <Field label="Department (optional)">
        <Select aria-label="Department" value={department} onChange={(event) => setDepartment(event.target.value)}>
          <option value="">No department selected</option>
          {departments.data?.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
        </Select>
        {departments.isError && <Button variant="secondary" size="sm" onClick={() => void departments.refetch()}>Retry loading departments</Button>}
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Closing date (optional)">
          <Input aria-label="Closing date" type="date" value={date} onChange={(event) => setDate(event.target.value)} />
        </Field>
        <Field label="Status">
          <Select aria-label="Status" value={status} onChange={(event) => setStatus(event.target.value as VacancyStatus)}>
            {Object.entries(VACANCY_STATUSES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </Select>
        </Field>
      </div>
      <Field label="Role description (optional)">
        <Textarea aria-label="Role description" rows={4} maxLength={3000} value={description} onChange={(event) => setDescription(event.target.value)} />
      </Field>
    </EditorModal>
  );
}

export function ApplicantEditor({ item, onClose, onSaved }: {
  item?: Applicant; onClose: () => void; onSaved: (name: string) => void;
}) {
  const [name, setName] = useState(item?.name ?? "");
  const [email, setEmail] = useState(item?.email ?? "");
  const [vacancy, setVacancy] = useState(item ? String(item.vacancy) : "");
  const [stage, setStage] = useState<ApplicantStage>(item?.stage ?? "applied");
  const [notes, setNotes] = useState(item?.notes ?? "");
  const choices = useQuery({
    queryKey: vacancyOptionsKey,
    queryFn: ({ signal }) => fetchVacancyOptions(signal),
  });
  const save = useMutation({
    mutationFn: () => saveApplicant(item?.id, {
      name: name.trim(), email: email.trim(), vacancy: Number(vacancy), stage, notes: notes.trim(),
    }),
    meta: { silent: true },
    onSuccess: () => onSaved(name.trim()),
  });

  return (
    <EditorModal title={item ? "Edit applicant" : "Add applicant"} label="Save applicant"
      pending={save.isPending} error={save.error} onClose={onClose} onSubmit={() => { if (name.trim() && vacancy) save.mutate(); }}>
      <Field label="Full name">
        <Input aria-label="Full name" required maxLength={150} value={name} onChange={(event) => setName(event.target.value)} />
      </Field>
      <Field label="Email (optional)">
        <Input aria-label="Email" type="email" maxLength={254} value={email} onChange={(event) => setEmail(event.target.value)} />
      </Field>
      <Field label="Vacancy">
        <Select aria-label="Vacancy" required value={vacancy} onChange={(event) => setVacancy(event.target.value)}>
          <option value="">{choices.isPending ? "Loading vacancies…" : "Choose a vacancy"}</option>
          {choices.data?.map((row) => <option key={row.id} value={row.id}>{row.title} · {row.status_label}</option>)}
        </Select>
        {choices.isError && <Button variant="secondary" size="sm" onClick={() => void choices.refetch()}>Retry loading vacancies</Button>}
        {choices.data?.length === 0 && <p className="mt-1 text-sm text-muted">Add a vacancy before recording an applicant.</p>}
      </Field>
      <Field label="Stage">
        <Select aria-label="Stage" value={stage} onChange={(event) => setStage(event.target.value as ApplicantStage)}>
          {Object.entries(APPLICANT_STAGES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </Select>
      </Field>
      <Field label="Recruitment notes (optional)">
        <Textarea aria-label="Recruitment notes" rows={4} maxLength={2000} value={notes} onChange={(event) => setNotes(event.target.value)} />
      </Field>
    </EditorModal>
  );
}
