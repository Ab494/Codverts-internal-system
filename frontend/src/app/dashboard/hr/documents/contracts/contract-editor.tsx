"use client";

import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { fetchDocumentEmployees, type DocumentEmployeeOption } from "@/lib/employee-documents-api";
import { CONTRACT_KINDS, fetchSignedDocuments, saveContract, type ContractKind, type EmploymentContract } from "@/lib/employment-contracts-api";
import { firstError } from "@/lib/errors";

export function ContractEditor({ contract, fixedEmployee, onClose, onSaved }: {
  fixedEmployee?: DocumentEmployeeOption;
  contract?: EmploymentContract;
  onClose: () => void;
  onSaved: (employee: string) => void;
}) {
  const [selection, setEmployee] = useState(contract ? String(contract.employee) : "");
  const employee = fixedEmployee ? String(fixedEmployee.id) : selection;
  const [kind, setKind] = useState<ContractKind | "">(contract?.kind ?? "");
  const [start, setStart] = useState(contract?.start_date ?? "");
  const [end, setEnd] = useState(contract?.end_date ?? "");
  const [document, setDocument] = useState(contract?.signed_document ? String(contract.signed_document) : "");

  const employees = useQuery({
    queryKey: ["employee-documents", "employee-options"],
    queryFn: ({ signal }) => fetchDocumentEmployees(signal),
    enabled: !fixedEmployee,
  });
  const documents = useQuery({
    queryKey: ["contracts", "signed-documents", employee],
    queryFn: ({ signal }) => fetchSignedDocuments(employee, signal),
    enabled: !!employee,
  });
  const person = fixedEmployee ?? employees.data?.find((item) => String(item.id) === employee);
  const save = useMutation({
    mutationFn: (selectedKind: ContractKind) => saveContract(contract?.id, {
      employee: Number(employee), kind: selectedKind, start_date: start, end_date: end || null,
      signed_document: document ? Number(document) : null,
    }),
    meta: { silent: true },
    onSuccess: () => onSaved(person?.name || person?.employee_id || "employee"),
  });
  function close() {
    if (!save.isPending) onClose();
  }

  return (
    <Modal title={contract ? "Edit contract" : "Add contract"} onClose={close}>
      <form className="space-y-4" onSubmit={(event) => {
        event.preventDefault();
        if (person && kind && !save.isPending) save.mutate(kind);
      }}>
        {fixedEmployee ? (
          <p className="text-[16px] font-medium">{fixedEmployee.name} · {fixedEmployee.employee_id}</p>
        ) : <Field label="Employee">
          <Select aria-label="Employee" required value={employee} disabled={employees.isPending}
            onChange={(event) => { setEmployee(event.target.value); setDocument(""); }}>
            <option value="">{employees.isPending ? "Loading employees…" : "Choose an employee"}</option>
            {employees.data?.map((item) => (
              <option key={item.id} value={item.id}>{item.name ? `${item.name} · ${item.employee_id}` : item.employee_id}</option>
            ))}
          </Select>
          {employees.isError && <Button variant="secondary" size="sm" onClick={() => void employees.refetch()}>Retry loading employees</Button>}
        </Field>}
        <Field label="Contract type">
          <Select aria-label="Contract type" required value={kind} onChange={(event) => setKind(event.target.value as ContractKind | "")}>
            <option value="">Choose a contract type</option>
            {Object.entries(CONTRACT_KINDS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </Select>
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Start date">
            <Input aria-label="Start date" type="date" required value={start} onChange={(event) => setStart(event.target.value)} />
          </Field>
          <Field label="End date (optional)">
            <Input aria-label="End date" type="date" min={start || undefined} value={end} onChange={(event) => setEnd(event.target.value)} />
          </Field>
        </div>
        <Field label="Signed document (optional)">
          <Select aria-label="Signed document" value={document} disabled={!employee || documents.isPending}
            onChange={(event) => setDocument(event.target.value)}>
            <option value="">No document linked</option>
            {documents.data?.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
          </Select>
          {employee && documents.isError && <Button variant="secondary" size="sm" onClick={() => void documents.refetch()}>Retry loading documents</Button>}
          {employee && documents.data?.length === 0 && (
            <p className="mt-1 text-sm text-muted">Upload a file as a Contract in the document register to link it here.</p>
          )}
        </Field>
        {save.error && <p role="alert" className="text-sm text-red-700">{firstError(save.error)}</p>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" disabled={save.isPending} onClick={close}>Cancel</Button>
          <Button type="submit" disabled={save.isPending || !person}>{save.isPending ? "Saving…" : "Save contract"}</Button>
        </div>
      </form>
    </Modal>
  );
}
