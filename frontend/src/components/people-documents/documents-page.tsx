"use client";

import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Button, buttonClass } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { DataTable, type Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/field";
import { PageHeader } from "@/components/ui/page-header";
import { Pagination } from "@/components/ui/pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchMe } from "@/lib/auth";
import {
  downloadEmployeeDocument, fetchEmployeeDocuments, type DocumentCategory, type DocumentScope, type EmployeeDocument,
} from "@/lib/employee-documents-api";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { useCan } from "@/lib/use-can";

import { DocumentEditor } from "./document-editor";

export function DocumentsPage({ scope }: { scope: DocumentScope }) {
  const isHr = scope === "hr";
  const { can, ready } = useCan();
  const account = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const client = useQueryClient();
  const editable: DocumentCategory[] = [
    ...(can("people.manage_contracts") ? ["contract" as const] : []),
    ...(can("people.manage_documents") ? ["letter", "certificate", "other"] as const : []),
  ];
  const allowed = !isHr || !!editable.length || can("people.view_contracts") || can("people.view_documents");
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search);
  const [editor, setEditor] = useState<EmployeeDocument | "new">();
  const [notice, setNotice] = useState("");
  const documents = useQuery({
    queryKey: ["employee-documents", account.data?.id, scope, page, deferredSearch],
    queryFn: ({ signal }) => fetchEmployeeDocuments(scope, page, deferredSearch, signal),
    enabled: allowed && !!account.data,
  });
  const download = useMutation({
    mutationFn: (item: EmployeeDocument) => downloadEmployeeDocument(scope, item),
    meta: { silent: true },
  });

  function actions(item: EmployeeDocument) {
    return (
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" size="sm" className="min-h-11" onClick={() => download.mutate(item)}
          disabled={download.isPending} aria-label={`Download ${item.title}`}>Download</Button>
        {isHr && editable.includes(item.category) && (
          <Button variant="ghost" size="sm" className="min-h-11" onClick={() => setEditor(item)}
            aria-label={`Edit details for ${item.title}`}>Edit</Button>
        )}
      </div>
    );
  }

  function expiry(item: EmployeeDocument) {
    return item.expires_on ? formatDate(`${item.expires_on}T12:00:00`) : "No expiry date";
  }

  const columns: Column<EmployeeDocument>[] = [
    { header: "Document", cell: (item) => <span className="font-medium text-ink">{item.title}</span> },
    ...(isHr ? [{ header: "Employee", cell: (item: EmployeeDocument) => item.employee_name || item.employee_code }] : []),
    { header: "Type", cell: (item) => item.category_label },
    { header: "Expiry date", cell: expiry },
    ...(isHr ? [{ header: "Employee access", cell: (item: EmployeeDocument) => item.visible_to_employee ? "Visible" : "HR only" }] : []),
    { header: "Action", cell: actions },
  ];

  const result = documents.data;
  const error = account.error ?? documents.error;

  return (
    <div className="mx-auto max-w-7xl p-4 sm:p-8">
      <PageHeader title={isHr ? "Contracts and documents" : "My documents"}
        actions={isHr && (
          <div className="flex flex-wrap gap-2">
            {(can("people.view_contracts") || can("people.manage_contracts")) && (
              <Link href="/dashboard/hr/documents/contracts" className={buttonClass("secondary", "md", "min-h-11")}>Contracts</Link>
            )}
            {!!editable.length && <Button className="min-h-11" onClick={() => setEditor("new")}>Upload document</Button>}
          </div>
        )} />
      {notice && <p role="status" className="mb-3 text-sm text-green-800">{notice}</p>}
      {download.isError && <p role="alert" className="mb-3 text-sm text-red-700">Couldn’t download the document. Try again.</p>}
      {ready && !allowed ? <EmptyState title="You don’t have access to these documents" />
        : error ? (
          <EmptyState title="Couldn’t load documents" description={firstError(error)}
            action={<Button variant="secondary" onClick={() => void (account.isError ? account.refetch() : documents.refetch())}>Try again</Button>} />
        ) : (
          <Card>
            {isHr && <Input type="search" aria-label="Search documents" placeholder="Search by document or employee"
              className="mb-4 min-h-11 sm:w-80" value={search} onChange={(event) => {
                setSearch(event.target.value);
                setPage(1);
              }} />}
            {documents.isPending ? <Skeleton className="h-28 w-full" /> : result?.results.length ? (
              <>
                <div className="hidden lg:block"><DataTable columns={columns} rows={result.results} rowKey={(item) => item.id} /></div>
                <ul className="divide-y divide-line rounded-card border border-line lg:hidden">
                  {result.results.map((item) => (
                    <li key={item.id} className="space-y-1 p-3 text-sm">
                      <p className="wrap-anywhere font-medium text-ink">{item.title}</p>
                      {isHr && <p className="text-muted">{item.employee_name || item.employee_code}</p>}
                      <p className="text-muted">{item.category_label} · {expiry(item)}</p>
                      {isHr && <p className="text-muted">{item.visible_to_employee ? "Visible to employee" : "HR only"}</p>}
                      {actions(item)}
                    </li>
                  ))}
                </ul>
              </>
            ) : deferredSearch.trim() ? (
              <EmptyState title="No documents match your search"
                action={<Button variant="secondary" onClick={() => { setSearch(""); setPage(1); }}>Clear search</Button>} />
            ) : (
              <EmptyState title={isHr ? "No documents yet" : "No documents have been shared with you yet"} />
            )}
            {result && (result.next || result.previous) && (
              <Pagination page={page} count={result.count} noun="documents" onPageChange={setPage}
                hasNext={!!result.next} hasPrevious={!!result.previous} />
            )}
          </Card>
        )}
      {editor && <DocumentEditor item={editor === "new" ? undefined : editor} categories={editable}
        onClose={() => setEditor(undefined)} onSaved={(title) => {
          setPage(1);
          setSearch("");
          setNotice(`Saved ${title}.`);
          setEditor(undefined);
          void client.invalidateQueries({ queryKey: ["employee-documents"] });
        }} />}
    </div>
  );
}
