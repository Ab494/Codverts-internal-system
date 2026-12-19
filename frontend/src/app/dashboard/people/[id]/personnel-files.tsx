"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ContractEditor } from "@/app/dashboard/hr/documents/contracts/contract-editor";
import { DocumentEditor } from "@/components/people-documents/document-editor";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Select } from "@/components/ui/field";
import { Pagination } from "@/components/ui/pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { fetchMe } from "@/lib/auth";
import {
  downloadEmployeeDocument, fetchEmployeeDocuments, type DocumentCategory, type EmployeeDocument,
} from "@/lib/employee-documents-api";
import { fetchContracts, type EmploymentContract } from "@/lib/employment-contracts-api";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import type { PeopleProfile } from "@/lib/people-api";
import { useCan } from "@/lib/use-can";

type Row = EmployeeDocument | EmploymentContract;
type Editor = { type: "document"; item?: EmployeeDocument } | { type: "contract"; item?: EmploymentContract };

function expiryLabel(date: string, today: string) {
  const days = (Date.parse(date) - Date.parse(today)) / 86400000;
  if (days < 0) return "Expired";
  if (days === 0) return "Expires today";
  if (days <= 30) return "Expires within 30 days";
  return "";
}

function dateLabel(value: string) {
  return formatDate(`${value}T12:00:00`);
}

export function PersonnelFiles({ person, section }: { person: PeopleProfile; section: "Documents" | "Contracts" }) {
  const [today] = useState(() => new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Africa/Nairobi", year: "numeric", month: "2-digit", day: "2-digit",
  }).format(new Date()));
  const contracts = section === "Contracts";
  const { can, ready } = useCan();
  const account = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("");
  const [editor, setEditor] = useState<Editor>();
  const [notice, setNotice] = useState("");
  const manageContracts = can("people.manage_contracts");
  const categories: DocumentCategory[] = [];
  if (manageContracts) categories.push("contract");
  if (can("people.manage_documents")) categories.push("letter", "certificate", "other");
  const readContracts = manageContracts || can("people.view_contracts");
  const readDocuments = can("people.manage_documents") || can("people.view_documents");
  const allowed = can("people.view_records") && (contracts ? readContracts : readDocuments || readContracts);
  const fixedEmployee = { id: person.id, name: person.full_name || person.email, employee_id: person.employee_id };
  const prefix = contracts ? ["contracts", "list"] : ["employee-documents"];
  const records = useQuery({
    queryKey: [...prefix, "personnel", contracts, account.data?.id, person.id, readContracts, readDocuments, page, status],
    enabled: ready && allowed && !!account.data,
    gcTime: 0,
    queryFn: async ({ signal }) => {
      const data = contracts
        ? await fetchContracts(page, "", status, signal, person.id)
        : await fetchEmployeeDocuments("hr", page, "", signal, person.id);
      const rows: Row[] = data.results;
      if (rows.some((row) => row.employee !== person.id)) {
        throw new Error("Could not verify the employee for these records.");
      }
      return { ...data, results: rows };
    },
  });
  const download = useMutation({
    mutationFn: (file: Pick<EmployeeDocument, "id" | "original_name">) => downloadEmployeeDocument("hr", file),
    meta: { silent: true },
  });

  function saved() {
    setEditor(undefined);
    setNotice(contracts ? "Contract saved." : "Document saved.");
    setPage(1);
    setStatus("");
    void client.invalidateQueries({ queryKey: ["employee-documents"] });
    void client.invalidateQueries({ queryKey: ["contracts", "list"] });
    void client.invalidateQueries({ queryKey: ["contracts", "signed-documents", String(person.id)] });
  }

  if (!ready || !allowed) return null;
  const data = records.data;
  const canAdd = contracts ? manageContracts : categories.length > 0;
  return (
    <Card className="rounded-[10px] shadow-none">
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h2 className="mr-auto text-[1.2rem] font-semibold">{section}</h2>
        {contracts && (
          <Select aria-label="Contract status" className="min-h-[44px] text-[0.9rem] sm:w-auto" value={status}
            onChange={(event) => { setStatus(event.target.value); setPage(1); setNotice(""); }}>
            <option value="">All contracts</option>
            <option value="active">Active</option>
            <option value="ending_soon">Ending in the next 30 days</option>
            <option value="expired">Expired</option>
            <option value="scheduled">Scheduled</option>
          </Select>
        )}
        {canAdd && (
          <Button className="min-h-[44px] text-[0.9rem]" onClick={() => {
            setNotice("");
            setEditor(contracts ? { type: "contract" } : { type: "document" });
          }}>{contracts ? "Add contract" : "Upload document"}</Button>
        )}
      </div>
      {notice && <p role="status" className="mb-3 text-[0.9rem]">{notice}</p>}
      {download.isError && <p role="alert" className="text-[0.9rem] text-red-700">Download failed. Try again.</p>}
      {records.isError ? (
        <EmptyState title={`Couldn’t load ${section.toLowerCase()}`} description={firstError(records.error)}
          action={<Button variant="secondary" onClick={() => void records.refetch()}>Try again</Button>} />
      ) : !data ? <Skeleton className="h-28 w-full" /> : !data.results.length ? (
        <EmptyState title={status ? "No contracts match this filter" : `No ${section.toLowerCase()} on file`} />
      ) : (
        <ul className="divide-y divide-line border-t border-line">
          {data.results.map((row) => {
            const expiry = "category" in row ? row.expires_on : row.status === "active" ? row.end_date : null;
            const warning = expiry ? expiryLabel(expiry, today) : "";
            const file = "category" in row ? { id: row.id, original_name: row.original_name }
              : row.signed_document ? { id: row.signed_document, original_name: row.signed_document_name } : null;
            const edit: Editor | null = "category" in row
              ? (categories.includes(row.category) ? { type: "document", item: row } : null)
              : (manageContracts ? { type: "contract", item: row } : null);
            const label = "category" in row ? row.title : `${row.kind_label} starting ${dateLabel(row.start_date)}`;
            return (
              <li key={row.id} className="grid items-center gap-3 py-4 text-[0.9rem] last:pb-0 lg:grid-cols-[1.3fr_1fr_auto]">
                {"category" in row ? (
                  <>
                    <div className="min-w-0 [overflow-wrap:anywhere]">
                      <p className="font-semibold">{row.title}</p>
                      <p className="text-[0.85rem] text-muted">{row.category_label} · {row.original_name}</p>
                    </div>
                    <div>
                      <p>{row.expires_on ? `${warning || "Expires"} · ${dateLabel(row.expires_on)}` : "No expiry date"}</p>
                      <p className="text-[0.85rem] text-muted">{row.visible_to_employee ? "Shared with employee" : "HR only"}</p>
                    </div>
                  </>
                ) : (
                  <>
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold">{row.kind_label}</span>
                        <StatusBadge status={row.status} />
                      </div>
                      <p className="mt-1 text-[0.85rem] text-muted">
                        {dateLabel(row.start_date)} {row.end_date ? `to ${dateLabel(row.end_date)}` : "· No end date"}
                      </p>
                      {warning && <p className="text-[0.85rem] font-medium">{warning}</p>}
                    </div>
                    <p className="text-[0.85rem] [overflow-wrap:anywhere]">{row.signed_document_title || "No signed document linked"}</p>
                  </>
                )}
                <div className="flex flex-wrap items-center gap-2">
                  {file && <Button variant="secondary" size="sm" className="min-h-[44px] text-[0.85rem]"
                    aria-label={`Download ${label}`} disabled={download.isPending}
                    onClick={() => download.mutate(file)}>Download</Button>}
                  {edit && <Button variant="ghost" size="sm" className="min-h-[44px] text-[0.85rem]"
                    aria-label={`Edit ${label}`} onClick={() => { setNotice(""); setEditor(edit); }}>Edit</Button>}
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {data && (data.next || data.previous) && (
        <Pagination page={page} count={data.count} hasNext={!!data.next} hasPrevious={!!data.previous}
          noun={section.toLowerCase()} onPageChange={setPage} />
      )}
      {editor?.type === "document" && (
        <DocumentEditor fixedEmployee={fixedEmployee} item={editor.item} categories={categories}
          onClose={() => setEditor(undefined)} onSaved={saved} />
      )}
      {editor?.type === "contract" && (
        <ContractEditor fixedEmployee={fixedEmployee} contract={editor.item}
          onClose={() => setEditor(undefined)} onSaved={saved} />
      )}
    </Card>
  );
}
