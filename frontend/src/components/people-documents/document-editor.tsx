"use client";

import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { firstError } from "@/lib/errors";
import {
  DOCUMENT_CATEGORIES, fetchDocumentEmployees, updateEmployeeDocument, uploadEmployeeDocument,
  type DocumentCategory, type DocumentEmployeeOption, type EmployeeDocument,
} from "@/lib/employee-documents-api";

export function DocumentEditor({ item, fixedEmployee, categories, onClose, onSaved }: {
  fixedEmployee?: DocumentEmployeeOption;
  item?: EmployeeDocument;
  categories: DocumentCategory[];
  onClose: () => void;
  onSaved: (title: string) => void;
}) {
  const [selection, setEmployee] = useState("");
  const employee = fixedEmployee ? String(fixedEmployee.id) : selection;
  const [category, setCategory] = useState<DocumentCategory | "">(categories.length === 1 ? categories[0] : "");
  const [title, setTitle] = useState(item?.title ?? "");
  const [expires, setExpires] = useState(item?.expires_on ?? "");
  const [visible, setVisible] = useState(item?.visible_to_employee ?? false);
  const [file, setFile] = useState<File>();
  const employees = useQuery({
    queryKey: ["employee-documents", "employee-options"],
    queryFn: ({ signal }) => fetchDocumentEmployees(signal),
    enabled: !item && !fixedEmployee,
  });

  const save = useMutation({
    mutationFn: async () => {
      if (item) {
        await updateEmployeeDocument(item.id, { title: title.trim(), expires_on: expires || null, visible_to_employee: visible });
        return;
      }
      if (!file) return;
      const body = new FormData();
      body.set("employee", employee);
      body.set("category", category);
      body.set("title", title.trim());
      body.set("visible_to_employee", String(visible));
      if (expires) body.set("expires_on", expires);
      body.set("file", file);
      await uploadEmployeeDocument(body);
    },
    meta: { silent: true },
    onSuccess: () => onSaved(title.trim()),
  });

  function close() {
    if (!save.isPending) onClose();
  }

  return (
    <Modal title={item ? "Edit document details" : "Upload document"} onClose={close}>
      <form className="space-y-4" onSubmit={(event) => {
        event.preventDefault();
        if (title.trim() && (item || (employee && category && file)) && !save.isPending) save.mutate();
      }}>
        {fixedEmployee && <p className="text-[16px] font-medium">{fixedEmployee.name} · {fixedEmployee.employee_id}</p>}
        {!item && (
          <>
            {!fixedEmployee && <Field label="Employee">
              <Select aria-label="Employee" required value={employee} disabled={employees.isPending}
                onChange={(event) => setEmployee(event.target.value)}>
                <option value="">{employees.isPending ? "Loading employees…" : "Choose an employee"}</option>
                {employees.data?.map((person) => (
                  <option key={person.id} value={person.id}>
                    {person.name ? `${person.name} · ${person.employee_id}` : person.employee_id}
                  </option>
                ))}
              </Select>
              {employees.isError && <Button variant="secondary" size="sm" onClick={() => void employees.refetch()}>Retry loading employees</Button>}
            </Field>}
            <Field label="Document type">
              <Select aria-label="Document type" required value={category}
                onChange={(event) => setCategory(event.target.value as DocumentCategory | "")}>
                <option value="">Choose a document type</option>
                {categories.map((code) => <option key={code} value={code}>{DOCUMENT_CATEGORIES[code]}</option>)}
              </Select>
            </Field>
            <Field label="File">
              <Input aria-label="File" type="file" required onChange={(event) => setFile(event.target.files?.[0])} />
            </Field>
          </>
        )}
        <Field label="Document title">
          <Input aria-label="Document title" required maxLength={150} value={title}
            onChange={(event) => setTitle(event.target.value)} />
        </Field>
        <Field label="Expiry date (optional)">
          <Input aria-label="Expiry date" type="date" value={expires} onChange={(event) => setExpires(event.target.value)} />
        </Field>
        <label className="flex items-center gap-2 text-sm text-ink">
          <input type="checkbox" checked={visible} onChange={(event) => setVisible(event.target.checked)} />
          Show this document to the employee in My space
        </label>
        {save.error && <p role="alert" className="text-sm text-red-700">{firstError(save.error)}</p>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" disabled={save.isPending} onClick={close}>Cancel</Button>
          <Button type="submit" disabled={save.isPending}>{save.isPending ? "Saving…" : item ? "Save changes" : "Upload document"}</Button>
        </div>
      </form>
    </Modal>
  );
}
