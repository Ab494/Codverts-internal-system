"use client";

import Link from "next/link";
import { useRef, useState, type KeyboardEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { isAxiosError } from "axios";

import { TimeOffDateRange } from "@/components/time-off/date-range";
import { Button, buttonClass } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Explain } from "@/components/ui/explain";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { PageHeader } from "@/components/ui/page-header";
import { Pagination } from "@/components/ui/pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { fetchMe } from "@/lib/auth";
import { firstError } from "@/lib/errors";
import { fetchMyProfile } from "@/lib/self-service-api";
import { fetchTimeOff, LEAVE_TYPES, requestTimeOff, type LeaveType } from "@/lib/time-off-api";

function RequestModal({ accountId, onClose, onSubmitted }: {
  accountId: number;
  onClose: () => void;
  onSubmitted: () => void;
}) {
  const queryClient = useQueryClient();
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [leaveType, setLeaveType] = useState<LeaveType | "">("");
  const [reason, setReason] = useState("");
  const [reviewing, setReviewing] = useState(false);
  const today = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Africa/Nairobi", year: "numeric", month: "2-digit", day: "2-digit",
  }).format(new Date());
  const endDate = end || start;
  const dates = { start_date: start, end_date: endDate };
  const days = start && endDate && endDate >= start
    ? (Date.parse(endDate) - Date.parse(start)) / 86_400_000 + 1
    : 0;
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
    <Modal title={reviewing ? "Review your leave request" : "Request time off"} onClose={close}>
      <form className="space-y-4" onKeyDown={keepFocusInForm} onSubmit={(event) => {
        event.preventDefault();
        if (!leaveType || !days || save.isPending) return;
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
              <dd className="text-ink">{leaveType && LEAVE_TYPES[leaveType]}</dd>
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
                <Select aria-label="Leave type" className="min-h-11" required value={leaveType}
                  onChange={(event) => setLeaveType(event.target.value as LeaveType | "")}>
                  <option value="">Choose a leave type</option>
                  {Object.entries(LEAVE_TYPES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                </Select>
              </Field>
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
          {days > 0 ? (
            <Explain value={days === 1 ? "1 calendar day" : `${days} calendar days`}
              steps={["Count from the start date through the end date, including both dates.", "Weekends are included."]} />
          ) : <p className="mt-1 text-sm text-muted">Choose your dates to see the total.</p>}
        </div>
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

export default function TimeOffPage() {
  const account = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const [page, setPage] = useState(1);
  const [showRequest, setShowRequest] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const requestButton = useRef<HTMLButtonElement>(null);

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
    queryKey: ["time-off", account.data?.id, "mine", page],
    queryFn: ({ signal }) => fetchTimeOff(page, signal),
    enabled: !!account.data,
  });
  const result = requests.data;
  const error = account.error ?? requests.error;
  const hasCurrentProfile = profile.data && profile.data.employment_status !== "terminated";

  return (
    <div className="max-w-3xl p-4 sm:p-8">
      <Link href="/dashboard/my-space" className={buttonClass("ghost", "sm", "-ml-3 mb-3")}>Back to My space</Link>
      <PageHeader title="Time off" actions={hasCurrentProfile && (
        <button type="button" ref={requestButton} className={buttonClass("primary", "md", "min-h-11")} onClick={() => {
          setSubmitted(false);
          setShowRequest(true);
        }}>Request time off</button>
      )} />
      {submitted && <p role="status" className="mb-4 text-sm text-green-800">Your time off request was sent for approval.</p>}
      {account.data && hasCurrentProfile && showRequest && (
        <RequestModal accountId={account.data.id} onClose={closeRequest} onSubmitted={() => {
          setPage(1);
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
      <section aria-labelledby="time-off-requests">
        <h2 id="time-off-requests" className="mb-3 text-base font-semibold text-ink">Your requests</h2>
        {error ? (
          <EmptyState title="Couldn’t load your requests" description={firstError(error)}
            action={<Button variant="secondary" onClick={() => void (account.isError ? account.refetch() : requests.refetch())}>Try again</Button>} />
        ) : requests.isPending ? (
          <Skeleton className="h-28 w-full" />
        ) : result?.results.length ? (
          <ul className="divide-y divide-line rounded-card border border-line bg-surface">
            {result.results.map((request) => (
              <li key={request.id} className="flex flex-wrap items-center justify-between gap-2 p-4 text-sm">
                <div>
                  <p><TimeOffDateRange {...request} /></p>
                  <p className="text-muted">
                    {request.leave_type ? `${LEAVE_TYPES[request.leave_type]} · ` : ""}
                    {request.days} {request.days === 1 ? "day" : "days"}
                  </p>
                </div>
                <StatusBadge status={request.status} />
              </li>
            ))}
          </ul>
        ) : <EmptyState title="You haven’t requested time off yet" />}
        {result && (result.previous || result.next) && (
          <Pagination page={page} count={result.count} noun="requests" hasPrevious={!!result.previous}
            hasNext={!!result.next} onPageChange={setPage} />
        )}
      </section>
    </div>
  );
}
