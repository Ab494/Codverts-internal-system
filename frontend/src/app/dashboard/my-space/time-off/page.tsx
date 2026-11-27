"use client";

import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { isAxiosError } from "axios";

import { TimeOffDateRange } from "@/components/time-off/date-range";
import { Button, buttonClass } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Field, Input } from "@/components/ui/field";
import { PageHeader } from "@/components/ui/page-header";
import { Pagination } from "@/components/ui/pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { fetchMe } from "@/lib/auth";
import { firstError } from "@/lib/errors";
import { fetchMyProfile } from "@/lib/self-service-api";
import { fetchTimeOff, requestTimeOff } from "@/lib/time-off-api";

function RequestForm({ accountId, onSubmitted }: { accountId: number; onSubmitted: () => void }) {
  const queryClient = useQueryClient();
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [reviewing, setReviewing] = useState(false);
  const [notice, setNotice] = useState(false);
  const today = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Africa/Nairobi", year: "numeric", month: "2-digit", day: "2-digit",
  }).format(new Date());
  const dates = { start_date: start, end_date: end || start };
  const save = useMutation({
    mutationFn: requestTimeOff,
    meta: { silent: true },
    onSuccess: () => {
      setNotice(true);
      setReviewing(false);
      setStart("");
      setEnd("");
      onSubmitted();
      void queryClient.invalidateQueries({ queryKey: ["time-off", accountId] });
    },
  });

  return (
    <Card className="mb-6">
      <h2 className="text-base font-semibold text-ink">{reviewing ? "Check your dates" : "Request time off"}</h2>
      {notice && <p role="status" className="mt-3 text-sm text-green-800">Your time off request was sent for approval.</p>}
      <form className="mt-4 space-y-4" onSubmit={(event) => {
        event.preventDefault();
        setNotice(false);
        save.reset();
        if (reviewing) save.mutate(dates);
        else setReviewing(true);
      }}>
        {reviewing ? (
          <>
            <p className="text-sm font-medium text-ink"><TimeOffDateRange {...dates} /></p>
            <p className="text-sm text-muted">Your manager will review this request. If you don’t have one, HR will review it.</p>
          </>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="First day off">
              <Input type="date" aria-label="First day off" required min={today} value={start}
                onChange={(event) => {
                  const nextStart = event.target.value;
                  setStart(nextStart);
                  if (end && end < nextStart) setEnd("");
                }} />
            </Field>
            <Field label="Last day off">
              <Input type="date" aria-label="Last day off" min={start || today} value={end || start}
                onChange={(event) => setEnd(event.target.value)} />
            </Field>
          </div>
        )}
        {save.error && <p role="alert" className="text-sm text-red-700">{firstError(save.error)}</p>}
        <div className="flex flex-wrap gap-2">
          {reviewing && <Button variant="secondary" disabled={save.isPending} onClick={() => setReviewing(false)}>Change dates</Button>}
          <Button type="submit" className="min-h-11" disabled={save.isPending}>
            {save.isPending ? "Sending…" : reviewing ? "Send request" : "Review dates"}
          </Button>
        </div>
      </form>
    </Card>
  );
}

export default function TimeOffPage() {
  const account = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const [page, setPage] = useState(1);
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
      <PageHeader title="Time off" />
      {account.data && hasCurrentProfile && <RequestForm accountId={account.data.id} onSubmitted={() => setPage(1)} />}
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
                <TimeOffDateRange {...request} />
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
