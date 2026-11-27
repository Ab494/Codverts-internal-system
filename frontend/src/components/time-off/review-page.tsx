"use client";

import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { isAxiosError } from "axios";

import { TimeOffDateRange } from "@/components/time-off/date-range";
import { Button, buttonClass } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { Pagination } from "@/components/ui/pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { fetchMe } from "@/lib/auth";
import { firstError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { decideTimeOff, fetchTimeOffReviews, LEAVE_TYPES, type ReviewScope, type ReviewView, type TimeOffDecision } from "@/lib/time-off-api";

export function TimeOffReviewPage({ scope }: { scope: ReviewScope }) {
  const account = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const [page, setPage] = useState(1);
  const [view, setView] = useState<ReviewView>("pending");
  const client = useQueryClient();
  const { confirm, confirmDialog } = useConfirm();
  const [notice, setNotice] = useState("");
  const key = ["time-off", account.data?.id, "review", scope];
  const queue = useQuery({
    queryKey: [...key, view, page],
    queryFn: ({ signal }) => fetchTimeOffReviews(scope, page, view, signal),
    enabled: !!account.data,
    retry: (failures, error) => !(isAxiosError(error) && error.response?.status === 403) && failures < 2,
  });
  const decision = useMutation({
    mutationFn: ({ id, status }: { id: number; status: TimeOffDecision; name: string }) => decideTimeOff(scope, id, status),
    onSuccess: (_response, { name, status }) => {
      setPage(1);
      if (scope === "hr" && queue.data?.count === 1) setView("reviewed");
      void client.invalidateQueries({ queryKey: key });
      setNotice(`Time off for ${name} was ${status === "approved" ? "approved" : "declined"}.`);
    },
    onError: () => void client.invalidateQueries({ queryKey: key }),
    meta: { silent: true },
  });
  const error = account.error ?? queue.error;
  const denied = isAxiosError(error) && error.response?.status === 403;

  function review(id: number, name: string, status: TimeOffDecision) {
    const verb = status === "approved" ? "Approve" : "Decline";
    confirm({ title: `${verb} time off for ${name}?`, confirmLabel: verb, danger: status === "rejected" }, () => {
      setNotice("");
      decision.mutate({ id, name, status });
    });
  }

  return (
    <div className="max-w-4xl p-4 sm:p-8">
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
      {denied ? (
        <EmptyState title="You don’t have access to review these requests" />
      ) : error ? (
        <EmptyState title="Couldn’t load requests" description={firstError(error)}
          action={<Button variant="secondary" onClick={() => void (account.isError ? account.refetch() : queue.refetch())}>Try again</Button>} />
      ) : queue.isPending ? (
        <Skeleton className="h-28 w-full" />
      ) : !queue.data?.results.length ? (
        <EmptyState title={view === "reviewed" ? "No reviewed requests yet" : "No requests waiting for you"} />
      ) : (
        <>
          <ul className="divide-y divide-line rounded-card border border-line bg-surface">
            {queue.data.results.map((item) => {
              const name = item.employee_name || item.employee_id;
              return (
                <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-ink">{name}</p>
                    <p className="text-sm text-muted"><TimeOffDateRange {...item} /></p>
                    <p className="text-sm text-muted">
                      {item.leave_type ? `${LEAVE_TYPES[item.leave_type]} · ` : ""}
                      {item.days} {item.days === 1 ? "day" : "days"}
                    </p>
                    {item.reason && <p className="mt-1 whitespace-pre-wrap wrap-anywhere text-sm text-ink">{item.reason}</p>}
                  </div>
                  {view === "reviewed" ? (
                    <div className="space-y-1 text-sm">
                      <StatusBadge status={item.status} />
                      {item.reviewed_by && <p className="text-muted">Reviewed by {item.reviewed_by}</p>}
                      {item.decided_at && <p className="text-muted">{formatDateTime(item.decided_at)}</p>}
                    </div>
                  ) : (
                    <div className="flex gap-2">
                      <Button variant="secondary" className="min-h-11" disabled={decision.isPending}
                        aria-label={`Decline time off for ${name}`} onClick={() => review(item.id, name, "rejected")}>Decline</Button>
                      <Button className="min-h-11" disabled={decision.isPending}
                        aria-label={`Approve time off for ${name}`} onClick={() => review(item.id, name, "approved")}>Approve</Button>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
          {(queue.data.previous || queue.data.next) && (
            <Pagination page={page} count={queue.data.count} noun="requests" hasPrevious={!!queue.data.previous}
              hasNext={!!queue.data.next} onPageChange={setPage} />
          )}
        </>
      )}
      {confirmDialog}
    </div>
  );
}
