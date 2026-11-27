"use client";

import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { isAxiosError } from "axios";

import { TimeOffDateRange } from "@/components/time-off/date-range";
import { Button, buttonClass } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { DataTable, type Column } from "@/components/ui/data-table";
import { Explain } from "@/components/ui/explain";
import { Input } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { NumberedPagination } from "@/components/ui/numbered-pagination";
import { PageSizeSelect } from "@/components/ui/table-tools";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { Pagination } from "@/components/ui/pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { fetchMe } from "@/lib/auth";
import { firstError } from "@/lib/errors";
import { formatDate, formatDateTime } from "@/lib/format";
import { decideTimeOff, fetchTimeOffReviews, LEAVE_TYPES, type ReviewRequest, type ReviewScope, type ReviewView, type TimeOffDecision } from "@/lib/time-off-api";

export function TimeOffReviewPage({ scope }: { scope: ReviewScope }) {
  const account = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search);
  const [selected, setSelected] = useState<ReviewRequest>();
  const [view, setView] = useState<ReviewView>("pending");
  const client = useQueryClient();
  const { confirm, confirmDialog } = useConfirm();
  const [notice, setNotice] = useState("");
  const key = ["time-off", account.data?.id, "review", scope];
  const isHr = scope === "hr";
  const queue = useQuery({
    queryKey: [...key, view, page, pageSize, deferredSearch],
    queryFn: ({ signal }) => fetchTimeOffReviews(scope, page, view, signal,
      isHr ? { pageSize, search: deferredSearch } : undefined),
    enabled: !!account.data,
    retry: (failures, error) => !(isAxiosError(error) && error.response?.status === 403) && failures < 2,
  });
  const decision = useMutation({
    mutationFn: ({ id, status }: { id: number; status: TimeOffDecision; name: string }) => decideTimeOff(scope, id, status),
    onSuccess: (_response, { name, status }) => {
      setPage(1);
      if (isHr && queue.data?.count === 1 && !deferredSearch.trim()) setView("reviewed");
      void client.invalidateQueries({ queryKey: key });
      setNotice(`Time off for ${name} was ${status === "approved" ? "approved" : "declined"}.`);
    },
    onError: () => void client.invalidateQueries({ queryKey: key }),
    meta: { silent: true },
  });
  const error = account.error ?? queue.error;
  const denied = isAxiosError(error) && error.response?.status === 403;

  function review(id: number, name: string, status: TimeOffDecision) {
    setSelected(undefined);
    const verb = status === "approved" ? "Approve" : "Decline";
    confirm({ title: `${verb} time off for ${name}?`, confirmLabel: verb, danger: status === "rejected" }, () => {
      setNotice("");
      decision.mutate({ id, name, status });
    });
  }

  function changeSearch(value: string) {
    setSearch(value);
    setPage(1);
  }

  function decisionButtons(item: ReviewRequest) {
    const name = item.employee_name || item.employee_id;
    return (
      <div className="flex gap-2">
        <Button variant="secondary" className="min-h-11" disabled={decision.isPending}
          aria-label={`Decline time off for ${name}`} onClick={() => review(item.id, name, "rejected")}>Decline</Button>
        <Button className="min-h-11" disabled={decision.isPending}
          aria-label={`Approve time off for ${name}`} onClick={() => review(item.id, name, "approved")}>Approve</Button>
      </div>
    );
  }

  function viewButton(item: ReviewRequest) {
    return (
      <Button variant="secondary" size="sm" className="min-h-11"
        aria-label={`View request for ${item.employee_name || item.employee_id}`}
        onClick={() => setSelected(item)}>View</Button>
    );
  }

  function leaveType(item: ReviewRequest) {
    return item.leave_type ? LEAVE_TYPES[item.leave_type] : "Not specified";
  }

  function stage(item: ReviewRequest) {
    return <StatusBadge status={item.status === "waiting_for_approval" ? item.status : "reviewed"} />;
  }

  function days(item: ReviewRequest) {
    return (
      <Explain value={item.days === 1 ? "1 day" : `${item.days} days`}
        steps={["Count from the start date through the end date, including both dates.", "Weekends are included."]} />
    );
  }

  const columns: Column<ReviewRequest>[] = [
    { header: "Name", cell: (item) => item.employee_name || item.employee_id },
    { header: "Leave type", cell: leaveType },
    { header: "From", cell: (item) => formatDate(item.start_date) },
    { header: "To", cell: (item) => formatDate(item.end_date) },
    { header: "Days", cell: days },
    { header: "Status", cell: stage },
    { header: "Action", cell: viewButton },
  ];

  const result = queue.data;
  const rows = result?.results ?? [];
  const content = denied ? (
    <EmptyState title="You don’t have access to review these requests" />
  ) : error ? (
    <EmptyState title="Couldn’t load requests" description={firstError(error)}
      action={<Button variant="secondary" onClick={() => void (account.isError ? account.refetch() : queue.refetch())}>Try again</Button>} />
  ) : queue.isPending ? (
    <Skeleton className="h-28 w-full" />
  ) : !rows.length ? (
    deferredSearch.trim() ? (
      <EmptyState title="No requests match your search"
        action={<Button variant="secondary" onClick={() => changeSearch("")}>Clear search</Button>} />
    ) : <EmptyState title={view === "reviewed" ? "No reviewed requests yet" : "No requests waiting for you"} />
  ) : (
    <>
      {isHr && (
        <div className="hidden lg:block">
          <DataTable columns={columns} rows={rows} rowKey={(item) => item.id} />
        </div>
      )}
      <ul className={`divide-y divide-line rounded-card border border-line bg-surface ${isHr ? "lg:hidden" : ""}`}>
        {rows.map((item) => (
          <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
            <div className="min-w-0">
              <p className="text-sm font-medium text-ink">{item.employee_name || item.employee_id}</p>
              <p className="text-sm text-muted"><TimeOffDateRange {...item} /></p>
              <p className="text-sm text-muted">{leaveType(item)}</p>
              {days(item)}
              {!isHr && item.reason && <p className="whitespace-pre-wrap wrap-anywhere text-sm">{item.reason}</p>}
            </div>
            {isHr ? <div className="flex flex-wrap items-center gap-3">{stage(item)}{viewButton(item)}</div> : decisionButtons(item)}
          </li>
        ))}
      </ul>
      {isHr && result ? (
        <NumberedPagination page={page} pageSize={pageSize} count={result.count}
          noun={result.count === 1 ? "request" : "requests"} onPageChange={setPage} />
      ) : result && (result.previous || result.next) && (
        <Pagination page={page} count={result.count} noun="requests" hasPrevious={!!result.previous}
          hasNext={!!result.next} onPageChange={setPage} />
      )}
    </>
  );

  return (
    <div className={`p-4 sm:p-8 ${isHr ? "mx-auto max-w-7xl" : "max-w-4xl"}`}>
      {scope === "team" && <Link href="/dashboard/my-team" className={buttonClass("ghost", "sm", "-ml-3 mb-3")}>Back to My team</Link>}
      <PageHeader title="Time off requests"
        description={scope === "hr" ? "Review requests from employees who don’t have an available manager." : "Review time off requested by people who report to you."} />
      {scope === "hr" && !denied && (
        <div role="group" aria-label="Request history" className="mb-4 flex flex-wrap gap-2">
          {([["pending", "Waiting for approval"], ["reviewed", "Reviewed"]] as const).map(([value, label]) => (
            <Button key={value} variant={view === value ? "primary" : "secondary"} aria-pressed={view === value}
              disabled={decision.isPending} onClick={() => {
                setPage(1);
                setView(value);
                decision.reset();
              }}>
              {label}
            </Button>
          ))}
        </div>
      )}
      {notice && <p role="status" className="mb-3 text-sm text-green-800">{notice}</p>}
      {decision.error && <p role="alert" className="mb-3 text-sm text-red-700">{firstError(decision.error)}</p>}
      {isHr && !denied ? (
        <Card>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <PageSizeSelect value={pageSize} onChange={(size) => {
              setPageSize(size);
              setPage(1);
            }} />
            <Input type="search" aria-label="Search HR leave requests" value={search}
              onChange={(event) => changeSearch(event.target.value)}
              placeholder="Search name, leave type or date" className="min-h-11 sm:w-72" />
          </div>
          {content}
        </Card>
      ) : content}
      {selected && (
        <Modal title={`Leave request for ${selected.employee_name || selected.employee_id}`}
          onClose={() => setSelected(undefined)}
          footer={<div className="flex flex-wrap justify-end gap-2">
            <Button variant="ghost" autoFocus onClick={() => setSelected(undefined)}>Close</Button>
            {selected.status === "waiting_for_approval" && decisionButtons(selected)}
          </div>}>
          <div className="space-y-2 text-sm">
            <StatusBadge status={selected.status} />
            <p>{leaveType(selected)}</p>
            <p><TimeOffDateRange {...selected} /></p>
            {days(selected)}
            {selected.reason && <p className="whitespace-pre-wrap wrap-anywhere"><strong>Reason</strong><br />{selected.reason}</p>}
            {selected.reviewed_by && <p className="text-muted">Reviewed by {selected.reviewed_by}</p>}
            {selected.decided_at && <p className="text-muted">{formatDateTime(selected.decided_at)}</p>}
          </div>
        </Modal>
      )}
      {confirmDialog}
    </div>
  );
}
