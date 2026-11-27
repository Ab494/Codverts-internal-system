"use client";

import Link from "next/link";
import { useDeferredValue, useRef, useState, type KeyboardEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { isAxiosError } from "axios";

import { TimeOffDateRange } from "@/components/time-off/date-range";
import { LeaveBalances } from "@/components/time-off/leave-balances";
import { Button, buttonClass } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { DataTable, type Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Explain } from "@/components/ui/explain";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { PageHeader } from "@/components/ui/page-header";
import { NumberedPagination } from "@/components/ui/numbered-pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { PageSizeSelect } from "@/components/ui/table-tools";
import { fetchMe } from "@/lib/auth";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { fetchMyProfile } from "@/lib/self-service-api";
import { countLeaveDays, dayCountSteps, fetchAvailableLeaveTypes, fetchTimeOff, requestTimeOff, type TimeOffRequest } from "@/lib/time-off-api";

function RequestModal({ accountId, onClose, onSubmitted }: {
  accountId: number;
  onClose: () => void;
  onSubmitted: () => void;
}) {
  const queryClient = useQueryClient();
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [leaveType, setLeaveType] = useState("");
  const [reason, setReason] = useState("");
  const [reviewing, setReviewing] = useState(false);
  const today = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Africa/Nairobi", year: "numeric", month: "2-digit", day: "2-digit",
  }).format(new Date());
  const endDate = end || start;
  const dates = { start_date: start, end_date: endDate };
  const options = useQuery({
    queryKey: ["leave-policies", "available", accountId, start],
    queryFn: ({ signal }) => fetchAvailableLeaveTypes(start, signal),
  });
  const policy = options.data?.find((item) => item.code === leaveType);
  const days = policy ? countLeaveDays(start, endDate, policy.day_count) : 0;
  const save = useMutation({
    mutationFn: requestTimeOff,
    meta: { silent: true },
    onSuccess: () => {
      onSubmitted();
      void queryClient.invalidateQueries({ queryKey: ["time-off", accountId] });
    },
  });

  function close() {
    if (!save.isPending) onClose();
  }

  function keepFocusInForm(event: KeyboardEvent<HTMLFormElement>) {
    if (event.key !== "Tab") return;
    const controls = event.currentTarget.querySelectorAll<HTMLElement>(
      "input:not(:disabled), select:not(:disabled), textarea:not(:disabled), summary, button:not(:disabled)",
    );
    const first = controls[0];
    const last = controls[controls.length - 1];
    if (event.target === (event.shiftKey ? first : last)) {
      event.preventDefault();
      (event.shiftKey ? last : first)?.focus();
    }
  }

  return (
    <Modal title={reviewing ? "Review your leave request" : "Request leave"} onClose={close}>
      <form className="space-y-4" onKeyDown={keepFocusInForm} onSubmit={(event) => {
        event.preventDefault();
        if (!policy || !days || save.isPending) return;
        if (reviewing) save.mutate({ ...dates, leave_type: leaveType, reason: reason.trim() });
        else setReviewing(true);
      }}>
        {reviewing ? (
          <dl className="space-y-3 text-sm">
            <div>
              <dt className="text-muted">Dates</dt>
              <dd className="text-ink"><TimeOffDateRange {...dates} /></dd>
            </div>
            <div>
              <dt className="text-muted">Leave type</dt>
              <dd className="text-ink">{policy?.name}</dd>
            </div>
            {reason.trim() && (
              <div>
                <dt className="text-muted">Reason</dt>
                <dd className="whitespace-pre-wrap wrap-anywhere text-ink">{reason.trim()}</dd>
              </div>
            )}
          </dl>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Start date">
              <Input type="date" aria-label="Start date" className="min-h-11" autoFocus required min={today} value={start}
                onChange={(event) => {
                  const nextStart = event.target.value;
                  setStart(nextStart);
                  if (end && end < nextStart) setEnd("");
                }} />
            </Field>
            <Field label="End date">
              <Input type="date" aria-label="End date" className="min-h-11" required min={start || today} value={endDate}
                onChange={(event) => setEnd(event.target.value)} />
            </Field>
            <div className="sm:col-span-2">
              <Field label="Leave type">
                <Select aria-label="Leave type" className="min-h-11" required value={policy?.code ?? ""}
                  disabled={options.isPending} onChange={(event) => setLeaveType(event.target.value)}>
                  <option value="">{options.isPending ? "Loading leave types…" : "Choose a leave type"}</option>
                  {options.data?.map((item) => <option key={item.code} value={item.code}>{item.name}</option>)}
                </Select>
              </Field>
              {options.isError && <Button variant="secondary" size="sm" onClick={() => void options.refetch()}>Retry loading leave types</Button>}
              {options.data?.length === 0 && <p className="mt-1 text-sm text-muted">No leave types are available for this start date. Contact HR if you need help.</p>}
            </div>
            <div className="sm:col-span-2">
              <Field label="Reason (optional)">
                <Textarea aria-label="Reason" aria-describedby="leave-reason-hint" rows={3} maxLength={500} value={reason}
                  onChange={(event) => setReason(event.target.value)} />
              </Field>
              <p id="leave-reason-hint" className="mt-1 text-xs text-muted">
                Your approver sees this. A short note is enough.
              </p>
            </div>
          </div>
        )}
        <div>
          <p className="text-sm font-medium text-ink">Days</p>
          {policy && start ? (
            <Explain value={`${days} ${policy.day_count} ${days === 1 ? "day" : "days"}`}
              steps={dayCountSteps(policy.day_count)} />
          ) : <p className="mt-1 text-sm text-muted">Choose your dates and leave type to see the total.</p>}
        </div>
        {policy && start && !days && <p className="text-sm text-muted">Choose dates that include a working day.</p>}
        {reviewing && <p className="text-sm text-muted">Your manager will review this request. If you don’t have one, HR will review it.</p>}
        {save.error && <p role="alert" className="text-sm text-red-700">{firstError(save.error)}</p>}
        <div className="flex flex-wrap justify-end gap-2">
          <Button variant="secondary" disabled={save.isPending} onClick={reviewing ? () => {
            save.reset();
            setReviewing(false);
          } : close}>{reviewing ? "Edit request" : "Cancel"}</Button>
          <Button type="submit" className="min-h-11" disabled={save.isPending}>
            {save.isPending ? "Sending…" : reviewing ? "Send request" : "Review request"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function LeaveDays({ days, day_count }: TimeOffRequest) {
  return (
    <Explain value={days === 1 ? "1 day" : `${days} days`}
      steps={dayCountSteps(day_count)} />
  );
}

function leaveTypeLabel(request: TimeOffRequest) {
  return request.leave_type_name || "Not specified";
}

function LeaveRequestDetails({ request, onClose }: { request: TimeOffRequest; onClose: () => void }) {
  return (
    <Modal title="Leave request details" onClose={onClose}
      footer={<Button variant="secondary" autoFocus onClick={onClose}>Close</Button>}>
      <div className="space-y-3 text-sm">
        <StatusBadge status={request.status} />
        <dl className="grid gap-3 sm:grid-cols-2">
          <div><dt className="text-muted">Leave type</dt><dd>{leaveTypeLabel(request)}</dd></div>
          <div><dt className="text-muted">Dates</dt><dd><TimeOffDateRange {...request} /></dd></div>
          <div><dt className="text-muted">Days</dt><dd><LeaveDays {...request} /></dd></div>
          {request.reason && (
            <div className="sm:col-span-2">
              <dt className="text-muted">Reason</dt>
              <dd className="whitespace-pre-wrap wrap-anywhere">{request.reason}</dd>
            </div>
          )}
        </dl>
      </div>
    </Modal>
  );
}

export default function TimeOffPage() {
  const account = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search);
  const [selected, setSelected] = useState<TimeOffRequest>();
  const detailsTrigger = useRef<HTMLButtonElement | null>(null);
  const [showRequest, setShowRequest] = useState(false);
  const [showBalances, setShowBalances] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const requestButton = useRef<HTMLButtonElement>(null);
  const balancesButton = useRef<HTMLButtonElement>(null);

  function closeBalances() {
    setShowBalances(false);
    balancesButton.current?.focus();
  }

  function closeRequest() {
    setShowRequest(false);
    requestButton.current?.focus();
  }
  const profile = useQuery({
    queryKey: ["self-service", account.data?.id, "profile"],
    queryFn: ({ signal }) => fetchMyProfile(signal),
    enabled: !!account.data,
    retry: (failures, error) => !(isAxiosError(error) && error.response?.status === 404) && failures < 2,
  });
  const requests = useQuery({
    queryKey: ["time-off", account.data?.id, "mine", page, pageSize, deferredSearch],
    queryFn: ({ signal }) => fetchTimeOff(page, pageSize, deferredSearch, signal),
    enabled: !!account.data,
  });
  const result = requests.data;
  const error = account.error ?? requests.error;
  const hasCurrentProfile = profile.data && profile.data.employment_status !== "terminated";

  function changeSearch(value: string) {
    setSearch(value);
    setPage(1);
  }

  function viewButton(request: TimeOffRequest) {
    return (
      <Button size="sm" variant="secondary" className="min-h-11"
        aria-label={`View leave request from ${formatDate(request.start_date)}`}
        onClick={(event) => {
          detailsTrigger.current = event.currentTarget;
          setSelected(request);
        }}>
        View
      </Button>
    );
  }

  const columns: Column<TimeOffRequest>[] = [
    { header: "Name", cell: () => profile.data?.full_name || account.data?.full_name || account.data?.email },
    { header: "Leave type", cell: leaveTypeLabel },
    { header: "From", cell: (item) => formatDate(item.start_date) },
    { header: "To", cell: (item) => formatDate(item.end_date) },
    { header: "Days", cell: (item) => <LeaveDays {...item} /> },
    { header: "Status", cell: (item) => <StatusBadge status={item.status} /> },
    { header: "Action", cell: viewButton },
  ];

  return (
    <div className="mx-auto max-w-7xl p-4 sm:p-8">
      <Link href="/dashboard/my-space" className={buttonClass("ghost", "sm", "-ml-3 mb-3")}>Back to My details</Link>
      <PageHeader title="Leave applications" actions={profile.data && (
        <div className="flex flex-wrap gap-2">
          <button type="button" ref={balancesButton} className={buttonClass("secondary", "md", "min-h-11")}
            onClick={() => setShowBalances(true)}>Leave balances</button>
          {hasCurrentProfile && (
            <button type="button" ref={requestButton} className={buttonClass("primary", "md", "min-h-11")} onClick={() => {
              setSubmitted(false);
              setShowRequest(true);
            }}>Apply for leave</button>
          )}
        </div>
      )} />
      {submitted && <p role="status" className="mb-4 text-sm text-green-800">Your leave request was sent for approval.</p>}
      {account.data && hasCurrentProfile && showRequest && (
        <RequestModal accountId={account.data.id} onClose={closeRequest} onSubmitted={() => {
          changeSearch("");
          setSubmitted(true);
          closeRequest();
        }} />
      )}
      {profile.isError && (
        <div className="mb-4">
          {isAxiosError(profile.error) && profile.error.response?.status === 404 ? (
            <EmptyState title="Your employee profile hasn’t been set up" description="Contact HR before requesting time off." />
          ) : (
            <EmptyState title="Couldn’t load your employee profile"
              action={<Button variant="secondary" onClick={() => void profile.refetch()}>Try again</Button>} />
          )}
        </div>
      )}
      {account.data && profile.data && showBalances && (
        <Modal title="Leave balances" size="lg" onClose={closeBalances}
          footer={<Button variant="secondary" autoFocus onClick={closeBalances}>Close</Button>}>
          <LeaveBalances accountId={account.data.id} />
        </Modal>
      )}
      <section aria-label="Leave history">
        <Card>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <PageSizeSelect value={pageSize} onChange={(size) => {
              setPageSize(size);
              setPage(1);
            }} />
            <Input type="search" aria-label="Search leave requests" value={search}
              onChange={(event) => changeSearch(event.target.value)}
              placeholder="Search leave type, status or date" className="min-h-11 sm:w-72" />
          </div>
          {error ? (
            <EmptyState title="Couldn’t load your requests" description={firstError(error)}
              action={<Button variant="secondary" onClick={() => void (account.isError ? account.refetch() : requests.refetch())}>Try again</Button>} />
          ) : requests.isPending ? (
            <Skeleton className="h-28 w-full" />
          ) : result?.results.length ? (
            <>
              <div className="hidden lg:block">
                <DataTable columns={columns} rows={result.results} rowKey={(item) => item.id} />
              </div>
              <ul className="divide-y divide-line rounded-card border border-line lg:hidden">
                {result.results.map((item) => (
                  <li key={item.id} className="p-3 text-sm">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <p className="font-medium text-ink">{leaveTypeLabel(item)}</p>
                      <StatusBadge status={item.status} />
                    </div>
                    <p className="mt-1 text-muted"><TimeOffDateRange {...item} /></p>
                    <div className="mt-1 flex items-start justify-between gap-2">
                      <LeaveDays {...item} />
                      {viewButton(item)}
                    </div>
                  </li>
                ))}
              </ul>
            </>
          ) : deferredSearch.trim() ? (
            <EmptyState title="No leave requests match your search"
              action={<Button variant="secondary" onClick={() => changeSearch("")}>Clear search</Button>} />
          ) : (
            <EmptyState title="You haven’t requested leave yet"
              description="Your requests and their status will appear here." />
          )}
          {result && result.count > 0 && (
            <NumberedPagination page={page} pageSize={pageSize} count={result.count}
              noun={result.count === 1 ? "request" : "requests"} onPageChange={setPage} />
          )}
        </Card>
      </section>
      {selected && <LeaveRequestDetails request={selected} onClose={() => {
        setSelected(undefined);
        detailsTrigger.current?.focus();
      }} />}
    </div>
  );
}
