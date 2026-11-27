"use client";

import Link from "next/link";
import { use, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";

import { Button, buttonClass } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { DataTable, type Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { Pagination } from "@/components/ui/pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import {
  fetchEmploymentHistory,
  fetchMaskedIdentifiers,
  fetchPeopleProfile,
  type EmploymentHistoryEntry,
  type PeopleProfile,
} from "@/lib/people-api";
import { EMPLOYMENT_TYPE_LABELS } from "@/lib/team-api";
import { useCan } from "@/lib/use-can";

import { PrivateIdentifiers } from "./private-identifiers";

const reasonLabels: Record<string, string> = {
  hired: "Hired",
  promotion: "Promotion",
  transfer: "Transfer",
  status_change: "Status change",
  contract_change: "Contract change",
  correction: "Correction",
  left: "Left the company",
};

const historyColumns: Column<EmploymentHistoryEntry>[] = [
  { header: "Effective date", cell: (record) => formatDate(record.effective_from) },
  { header: "Change", cell: (record) => reasonLabels[record.reason] ?? record.reason },
  { header: "Position", className: "hidden sm:table-cell", cell: (record) => record.position_title || "Unassigned" },
  { header: "Department", className: "hidden lg:table-cell", cell: (record) => record.department_name || "Unassigned" },
  { header: "Status", cell: (record) => <StatusBadge status={record.status} /> },
];

function EmploymentHistory({ id }: { id: string }) {
  const [page, setPage] = useState(1);
  const history = useQuery({
    queryKey: ["people", id, "history", page],
    queryFn: ({ signal }) => fetchEmploymentHistory(id, page, signal),
  });

  return (
    <section aria-labelledby="employment-history">
      <h2 id="employment-history" className="mb-3 text-base font-semibold text-ink">Employment history</h2>
      {history.isError ? (
        <EmptyState
          title="Couldn’t load employment history"
          description={firstError(history.error)}
          action={<Button variant="secondary" onClick={() => void history.refetch()}>Try again</Button>}
        />
      ) : (
        <DataTable
          columns={historyColumns}
          rows={history.data?.results}
          rowKey={(record) => record.id}
          isLoading={history.isPending}
          emptyTitle="No employment history recorded"
        />
      )}
      {history.data && history.data.count > 0 && (
        <Pagination
          page={page}
          count={history.data.count}
          hasNext={!!history.data.next}
          hasPrevious={!!history.data.previous}
          noun={history.data.count === 1 ? "record" : "records"}
          onPageChange={setPage}
        />
      )}
    </section>
  );
}

function ProfileDetails({ person }: { person: PeopleProfile }) {
  const facts = [
    ["Employee ID", person.employee_id],
    ["Job title", person.job_title || "Unassigned"],
    ["Department", person.department_name || "Unassigned"],
    ["Supervisor", person.supervisor_name || "Unassigned"],
    ["Employment type", EMPLOYMENT_TYPE_LABELS[person.employment_type] ?? person.employment_type],
    ["Start date", formatDate(person.date_hired)],
    ...(person.date_ended ? [["End date", formatDate(person.date_ended)]] : []),
    ["Work email", person.email],
    ["Phone", person.phone || "Not on file"],
  ];

  return (
    <Card>
      <h2 className="text-base font-semibold text-ink">Employee details</h2>
      <dl className="mt-4 grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2">
        {facts.map(([label, value]) => (
          <div key={label} className="min-w-0">
            <dt className="text-sm text-muted">{label}</dt>
            <dd className="mt-0.5 break-words text-sm font-medium text-ink">{value}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

function EmployeeProfile({ id }: { id: string }) {
  const { ready, can } = useCan();
  const allowed = can("people.view_records");
  const canReveal = can("people.view_sensitive_ids");
  const profile = useQuery({
    queryKey: ["people", id, "profile"],
    queryFn: ({ signal }) => fetchPeopleProfile(id, signal),
    enabled: allowed,
  });
  const identifiers = useQuery({
    queryKey: ["people", id, "identifiers"],
    queryFn: ({ signal }) => fetchMaskedIdentifiers(id, signal),
    enabled: allowed && profile.isSuccess,
  });

  if (ready && !allowed) return <EmptyState title="You don’t have access to this profile" />;

  return (
    <div className="p-4 sm:p-8">
      <Link href="/dashboard/people" className={buttonClass("ghost", "sm", "-ml-3 mb-3")}>
        <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Back to People
      </Link>
      {profile.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : profile.isError ? (
        <EmptyState
          title="Couldn’t load the employee profile"
          description={firstError(profile.error)}
          action={<Button variant="secondary" onClick={() => void profile.refetch()}>Try again</Button>}
        />
      ) : (
        <>
          <PageHeader
            title={profile.data.full_name || profile.data.email}
            actions={<StatusBadge status={profile.data.employment_status} />}
          />
          <div className="mb-6 grid items-start gap-4 xl:grid-cols-2">
            <ProfileDetails person={profile.data} />
            {identifiers.isError ? (
              <EmptyState
                title="Couldn’t load private identifiers"
                description={firstError(identifiers.error)}
                action={<Button variant="secondary" onClick={() => void identifiers.refetch()}>Try again</Button>}
              />
            ) : identifiers.data ? (
              <PrivateIdentifiers
                key={`${id}:${canReveal}`}
                id={id}
                identifiers={identifiers.data}
                canReveal={canReveal}
              />
            ) : (
              <Skeleton className="h-40 w-full" />
            )}
          </div>
          <EmploymentHistory id={id} />
        </>
      )}
    </div>
  );
}

export default function PeopleProfilePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  if (!/^[1-9]\d*$/.test(id)) {
    return <EmptyState title="Employee profile not found" action={<Link href="/dashboard/people">Back to People</Link>} />;
  }
  return <EmployeeProfile key={id} id={id} />;
}
