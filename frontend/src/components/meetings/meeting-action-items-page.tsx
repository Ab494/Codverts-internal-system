"use client";

import { useState } from "react";
import Link from "next/link";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { DataTable, type Column } from "@/components/ui/data-table";
import { PageHeader } from "@/components/ui/page-header";
import { fetchAllActionItems, type ActionItem } from "@/lib/meetings-api";
import { PRIORITY_LABEL, STATUS_LABEL, shortDate } from "@/lib/task-ui";

const PAGE_SIZE = 25;

export function MeetingActionItemsPage() {
  const [mine, setMine] = useState(false);
  const [open, setOpen] = useState(true);
  const [page, setPage] = useState(1);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["all-action-items", { mine, open, page }],
    queryFn: () => fetchAllActionItems({ mine: mine ? "1" : undefined, open: open ? "1" : undefined, page }),
    placeholderData: keepPreviousData,
  });

  const columns: Column<ActionItem>[] = [
    { header: "Action item", cell: (t) => <span className="font-medium text-ink">{t.title}</span> },
    {
      header: "Source meeting",
      cell: (t) =>
        t.source_meeting ? (
          <Link href={`/dashboard/meetings/${t.source_meeting}`} className="text-brand-700 hover:underline">
            {t.source_meeting_title}
          </Link>
        ) : (
          "—"
        ),
    },
    { header: "Responsible", cell: (t) => t.assignee_name || "Unassigned" },
    { header: "Project", cell: (t) => t.project_name || "—" },
    {
      header: "Deadline",
      cell: (t) => (
        <span className={t.is_overdue ? "font-medium text-red-600" : undefined}>
          {shortDate(t.due_date)}
          {t.is_overdue && " · overdue"}
        </span>
      ),
    },
    { header: "Priority", cell: (t) => PRIORITY_LABEL[t.priority] ?? t.priority },
    { header: "Status", cell: (t) => STATUS_LABEL[t.status] ?? t.status },
  ];

  const pages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1;
  const toggle = "flex items-center gap-2 text-sm text-gray-700";

  return (
    <div className="p-6">
      <PageHeader
        title="Action Items"
        description="Follow-up tasks created from meetings. They are ordinary tasks, so they also appear in Tasks."
      />
      <div className="mb-4 flex flex-wrap gap-5">
        <label className={toggle}>
          <input type="checkbox" checked={open} onChange={(e) => { setOpen(e.target.checked); setPage(1); }} />
          Outstanding only
        </label>
        <label className={toggle}>
          <input type="checkbox" checked={mine} onChange={(e) => { setMine(e.target.checked); setPage(1); }} />
          Assigned to me
        </label>
      </div>
      <DataTable
        columns={columns}
        rows={data?.results}
        rowKey={(t) => t.id}
        isLoading={isLoading}
        isError={isError}
        emptyTitle="No action items"
        emptyDescription="Create action items from a meeting's minutes, agenda or Action items tab."
      />
      {data && data.count > PAGE_SIZE && (
        <div className="mt-4 flex items-center justify-between text-sm text-muted">
          <span>Page {page} of {pages}</span>
          <div className="flex gap-2">
            <button type="button" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-gray-700 disabled:opacity-50">Previous</button>
            <button type="button" disabled={page >= pages} onClick={() => setPage((p) => p + 1)} className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-gray-700 disabled:opacity-50">Next</button>
          </div>
        </div>
      )}
    </div>
  );
}
