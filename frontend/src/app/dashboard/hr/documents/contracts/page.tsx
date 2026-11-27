"use client";

import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Button, buttonClass } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { DataTable, type Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Input, Select } from "@/components/ui/field";
import { PageHeader } from "@/components/ui/page-header";
import { Pagination } from "@/components/ui/pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { downloadEmployeeDocument } from "@/lib/employee-documents-api";
import { fetchContracts, type EmploymentContract } from "@/lib/employment-contracts-api";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { useCan } from "@/lib/use-can";

import { ContractEditor } from "./contract-editor";

function dateLabel(value: string | null) {
  return value ? formatDate(`${value}T12:00:00`) : "No end date";
}

export default function ContractsPage() {
  const { ready, can } = useCan();
  const canEdit = can("people.manage_contracts");
  const allowed = canEdit || can("people.view_contracts");
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [editor, setEditor] = useState<EmploymentContract | "new">();
  const [notice, setNotice] = useState("");
  const deferredSearch = useDeferredValue(search);
  const client = useQueryClient();
  const contracts = useQuery({
    queryKey: ["contracts", "list", page, deferredSearch, status],
    queryFn: ({ signal }) => fetchContracts(page, deferredSearch, status, signal),
    enabled: allowed,
  });
  const download = useMutation({
    mutationFn: (item: { id: number; original_name: string }) => downloadEmployeeDocument("hr", item),
    meta: { silent: true },
  });

  function signedFile(item: EmploymentContract) {
    const id = item.signed_document;
    if (!id) return <span className="text-muted">No document linked</span>;
    return (
      <Button variant="secondary" size="sm" className="min-h-11 max-w-full"
        disabled={download.isPending} onClick={() => download.mutate({ id, original_name: item.signed_document_name })}>
        Download<span className="sr-only"> {item.signed_document_title}</span>
      </Button>
    );
  }

  function editButton(item: EmploymentContract) {
    return <Button variant="secondary" size="sm" className="min-h-11" onClick={() => setEditor(item)}
      aria-label={`Edit contract for ${item.employee_name || item.employee_code}`}>Edit</Button>;
  }

  const columns: Column<EmploymentContract>[] = [
    { header: "Employee", cell: (item) => item.employee_name || item.employee_code },
    { header: "Contract type", cell: (item) => item.kind_label },
    { header: "Start date", cell: (item) => dateLabel(item.start_date) },
    { header: "End date", cell: (item) => dateLabel(item.end_date) },
    { header: "Status", cell: (item) => <StatusBadge status={item.status} /> },
    { header: "Signed document", cell: signedFile },
    ...(canEdit ? [{ header: "Action", cell: editButton }] : []),
  ];
  const result = contracts.data;

  function resetFilters() {
    setSearch("");
    setStatus("");
    setPage(1);
  }

  return (
    <div className="mx-auto max-w-7xl p-4 sm:p-8">
      <Link href="/dashboard/hr/documents" className={buttonClass("ghost", "sm", "-ml-3 mb-3")}>Back to documents</Link>
      <PageHeader title="Contracts" actions={canEdit && <Button className="min-h-11" onClick={() => setEditor("new")}>Add contract</Button>} />
      {notice && <p role="status" className="mb-3 text-sm text-green-800">{notice}</p>}
      {download.isError && <p role="alert" className="mb-3 text-sm text-red-700">Couldn’t download the document. Try again.</p>}
      {ready && !allowed ? <EmptyState title="You don’t have access to contracts" />
        : contracts.isError ? (
          <EmptyState title="Couldn’t load contracts" description={firstError(contracts.error)}
            action={<Button variant="secondary" onClick={() => void contracts.refetch()}>Try again</Button>} />
        ) : !ready ? <Skeleton className="h-28 w-full" /> : (
          <Card>
            <div className="mb-4 flex flex-wrap gap-3">
              <Input type="search" aria-label="Search employees" placeholder="Search by name or employee ID" className="min-h-11 sm:w-72"
                value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
              <Select aria-label="Filter contracts by status" className="min-h-11 sm:w-64" value={status}
                onChange={(event) => { setStatus(event.target.value); setPage(1); }}>
                <option value="">All contracts</option>
                <option value="ending_soon">Ending in the next 30 days</option>
                <option value="active">Active</option>
                <option value="scheduled">Scheduled</option>
                <option value="expired">Expired</option>
              </Select>
            </div>
            {contracts.isPending ? <Skeleton className="h-28 w-full" /> : result?.results.length ? (
              <>
                <div className="hidden lg:block"><DataTable columns={columns} rows={result.results} rowKey={(item) => item.id} /></div>
                <ul className="divide-y divide-line rounded-card border border-line lg:hidden">
                  {result.results.map((item) => (
                    <li key={item.id} className="space-y-2 p-3 text-sm">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <p className="font-medium text-ink">{item.employee_name || item.employee_code}</p>
                        <StatusBadge status={item.status} />
                      </div>
                      <p>{item.kind_label}</p>
                      <p className="text-muted">{item.end_date
                        ? `${dateLabel(item.start_date)} to ${dateLabel(item.end_date)}`
                        : `From ${dateLabel(item.start_date)} · No end date`}</p>
                      <div className="flex flex-wrap items-center gap-3">{signedFile(item)}{canEdit && editButton(item)}</div>
                    </li>
                  ))}
                </ul>
              </>
            ) : deferredSearch.trim() || status ? (
              <EmptyState title="No contracts match your filters" action={<Button variant="secondary" onClick={resetFilters}>Clear filters</Button>} />
            ) : <EmptyState title="No contracts yet" />}
            {result && (result.next || result.previous) && (
              <Pagination page={page} count={result.count} noun="contracts" onPageChange={setPage}
                hasNext={!!result.next} hasPrevious={!!result.previous} />
            )}
          </Card>
        )}
      {editor && <ContractEditor contract={editor === "new" ? undefined : editor} onClose={() => setEditor(undefined)}
        onSaved={(name) => {
          resetFilters();
          setEditor(undefined);
          setNotice(`Contract saved for ${name}.`);
          void client.invalidateQueries({ queryKey: ["contracts", "list"] });
        }} />}
    </div>
  );
}
