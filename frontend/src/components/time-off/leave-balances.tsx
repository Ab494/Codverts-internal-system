"use client";

import { useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Explain } from "@/components/ui/explain";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchMyLeaveBalances, type LeaveBalance } from "@/lib/time-off-api";

function days(value: number) {
  return `${value} ${value === 1 ? "day" : "days"}`;
}

function BalanceCard({ balance, year }: { balance: LeaveBalance; year: number }) {
  const { allowance, approved, pending, remaining } = balance;
  return (
    <Card>
      <h3 className="font-semibold text-ink">{balance.name}</h3>
      {remaining === null ? (
        <p className="mt-2 text-sm text-muted">No yearly allowance set</p>
      ) : (
        <Explain
          value={remaining < 0 ? `${days(-remaining)} over allowance` : `${days(remaining)} left`}
          steps={[
            `Start with your ${year} allowance of ${days(allowance ?? 0)}.`,
            `Subtract ${days(approved)} of approved leave that fall in ${year}.`,
            `The result is ${days(Math.abs(remaining))} ${remaining < 0 ? "over your allowance" : "left"}.`,
            "Requests waiting for approval don’t use your allowance yet.",
          ]}
        />
      )}
      <dl className="mt-2 space-y-1 border-t border-line pt-2 text-sm">
        <div className="flex flex-wrap items-center justify-between gap-x-3">
          <dt className="text-muted">Yearly allowance</dt>
          <dd className="font-medium text-ink">{allowance === null ? "Not set" : days(allowance)}</dd>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-x-3">
          <dt className="text-muted">Approved leave</dt>
          <dd><Explain value={days(approved)} steps={[`Count the days from your approved requests that fall in ${year}.`]} /></dd>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-x-3">
          <dt className="text-muted">Waiting for approval</dt>
          <dd><Explain value={days(pending)} steps={[`Count the days from requests still waiting for approval that fall in ${year}.`]} /></dd>
        </div>
      </dl>
    </Card>
  );
}

export function LeaveBalances({ accountId }: { accountId: number }) {
  const balances = useQuery({
    queryKey: ["time-off", accountId, "balances"],
    queryFn: ({ signal }) => fetchMyLeaveBalances(signal),
  });
  const result = balances.data;

  return (
    <section aria-labelledby="leave-balances-title" className="mb-6">
      <h2 id="leave-balances-title" className="mb-3 text-base font-semibold text-ink">
        Leave balances{result ? ` · ${result.year}` : ""}
      </h2>
      {balances.isError ? (
        <EmptyState title="Couldn’t load your leave balances"
          action={<Button variant="secondary" onClick={() => void balances.refetch()}>Try again</Button>} />
      ) : balances.isPending ? (
        <Skeleton className="h-28 w-full" />
      ) : result?.balances.length ? (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {result.balances.map((balance) => <BalanceCard key={balance.code} balance={balance} year={result.year} />)}
        </div>
      ) : (
        <EmptyState title="No leave balances to show yet"
          description="Your balance appears when HR sets an allowance or you have a leave request for this year." />
      )}
    </section>
  );
}
