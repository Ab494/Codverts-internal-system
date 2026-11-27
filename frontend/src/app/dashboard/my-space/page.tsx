"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { isAxiosError } from "axios";

import { Button, buttonClass } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { fetchMe } from "@/lib/auth";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { fetchMyProfile } from "@/lib/self-service-api";
import { EMPLOYMENT_TYPE_LABELS } from "@/lib/team-api";

export default function MySpacePage() {
  const account = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const profile = useQuery({
    queryKey: ["self-service", account.data?.id, "profile"],
    queryFn: ({ signal }) => fetchMyProfile(signal),
    enabled: !!account.data,
    retry: (failureCount, error) =>
      !(isAxiosError(error) && error.response?.status === 404) && failureCount < 2,
  });

  const person = profile.data;
  const error = account.error ?? profile.error;
  const missingProfile = isAxiosError(error) && error.response?.status === 404 && !account.isError;
  const employment = person ? [
    ["Job title", person.job_title || "Unassigned"],
    ["Department", person.department_name || "Unassigned"],
    ["Supervisor", person.supervisor_name || "Unassigned"],
    ["Employment type", EMPLOYMENT_TYPE_LABELS[person.employment_type] ?? person.employment_type],
    ["Start date", formatDate(person.date_hired)],
    ...(person.date_ended ? [["End date", formatDate(person.date_ended)]] : []),
  ] : [];

  return (
    <div className="p-4 sm:p-8">
      <PageHeader title="My space" actions={person && person.employment_status !== "terminated" && (
        <Link href="/dashboard/my-space/time-off" className={buttonClass()}>Request time off</Link>
      )} />
      {missingProfile ? (
        <EmptyState title="Your employee profile hasn’t been set up" description="Contact HR to get access to your details." />
      ) : error ? (
        <EmptyState
          title="Couldn’t load your details"
          description={firstError(error)}
          action={<Button variant="secondary" onClick={() => void (account.isError ? account.refetch() : profile.refetch())}>Try again</Button>}
        />
      ) : person ? (
        <div className="grid max-w-4xl items-start gap-4 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
          <Card>
            <h2 className="break-words text-base font-semibold text-ink">{person.full_name || person.email}</h2>
            <dl className="mt-4 space-y-3 text-sm">
              <div>
                <dt className="text-muted">Employee ID</dt>
                <dd className="mt-0.5 font-medium text-ink">{person.employee_id}</dd>
              </div>
              <div>
                <dt className="text-muted">Work email</dt>
                <dd className="mt-0.5 break-words font-medium text-ink">{person.email}</dd>
              </div>
            </dl>
          </Card>
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-ink">Employment details</h2>
              <StatusBadge status={person.employment_status} />
            </div>
            <dl className="mt-4 grid gap-x-6 gap-y-4 text-sm sm:grid-cols-2">
              {employment.map(([label, value]) => (
                <div key={label}>
                  <dt className="text-muted">{label}</dt>
                  <dd className="mt-0.5 break-words font-medium text-ink">{value}</dd>
                </div>
              ))}
            </dl>
          </Card>
        </div>
      ) : (
        <Skeleton className="h-40 w-full max-w-4xl" />
      )}
    </div>
  );
}
