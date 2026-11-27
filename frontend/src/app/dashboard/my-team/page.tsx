"use client";

import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { isAxiosError } from "axios";

import { Button, buttonClass } from "@/components/ui/button";
import { DataTable, type Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Explain } from "@/components/ui/explain";
import { Input } from "@/components/ui/field";
import { PageHeader } from "@/components/ui/page-header";
import { Pagination } from "@/components/ui/pagination";
import { StatusBadge } from "@/components/ui/status-badge";
import { fetchMe } from "@/lib/auth";
import { firstError } from "@/lib/errors";
import { fetchMyTeam, type DirectReport } from "@/lib/self-service-api";

const columns: Column<DirectReport>[] = [
  {
    header: "Name",
    cell: (person) => (
      <>
        <p className="font-medium text-ink">{person.full_name || "Name unavailable"}</p>
        {person.job_title && <p className="mt-0.5 text-xs text-muted sm:hidden">{person.job_title}</p>}
        {person.department_name && <p className="mt-0.5 text-xs text-muted md:hidden">{person.department_name}</p>}
      </>
    ),
  },
  { header: "Job title", className: "hidden sm:table-cell", cell: (person) => person.job_title || "Unassigned" },
  { header: "Department", className: "hidden md:table-cell", cell: (person) => person.department_name || "Unassigned" },
  { header: "Status", cell: (person) => <StatusBadge status={person.employment_status} /> },
];

export default function MyTeamPage() {
  const account = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search);
  const team = useQuery({
    queryKey: ["self-service", account.data?.id, "team", page, deferredSearch],
    queryFn: ({ signal }) => fetchMyTeam(page, deferredSearch, signal),
    enabled: !!account.data,
    retry: (failureCount, error) =>
      !(isAxiosError(error) && error.response?.status === 403) && failureCount < 2,
  });

  const denied = isAxiosError(team.error) && team.error.response?.status === 403;
  const error = account.error ?? team.error;
  const result = team.data;
  const teamCount = result && result.count > 0 ? (
    <Explain
      value={deferredSearch.trim()
        ? `${result.count} ${result.count === 1 ? "match" : "matches"}`
        : result.count === 1 ? "1 person reports to you" : `${result.count} people report to you`}
      steps={[
        "Find employees who have you listed as their supervisor.",
        "Leave out employees who no longer work here.",
        ...(deferredSearch.trim() ? ["Keep only employees who match your search."] : []),
        "Count everyone left on the list, including people on other pages.",
      ]}
    />
  ) : null;

  function changeSearch(value: string) {
    setSearch(value);
    setPage(1);
  }

  return (
    <div className="p-4 sm:p-8">
      <PageHeader title="My team" actions={team.isSuccess && (
        <Link href="/dashboard/my-team/time-off" className={buttonClass()}>Review time off</Link>
      )} />
      {denied ? (
        <EmptyState title="No one reports to you yet" description="If someone should be on your team, ask HR to check their supervisor." />
      ) : error ? (
        <EmptyState
          title="Couldn’t load your team"
          description={firstError(error)}
          action={<Button variant="secondary" onClick={() => void (account.isError ? account.refetch() : team.refetch())}>Try again</Button>}
        />
      ) : (
        <>
          <Input
            type="search"
            aria-label="Search your team"
            placeholder="Search by name, job title or department"
            className="mb-4 sm:w-80"
            value={search}
            onChange={(event) => changeSearch(event.target.value)}
          />
          {team.data?.count === 0 && deferredSearch.trim() ? (
            <EmptyState
              title="No one matches your search"
              action={<Button variant="secondary" onClick={() => changeSearch("")}>Clear search</Button>}
            />
          ) : (
            <DataTable
              columns={columns}
              rows={team.data?.results}
              rowKey={(report) => report.id}
              isLoading={team.isPending}
              emptyTitle="No one reports to you yet"
            />
          )}
          {result && (result.next || result.previous) ? (
            <Pagination
              page={page}
              count={result.count}
              hasNext={!!result.next}
              hasPrevious={!!result.previous}
              summary={teamCount}
              onPageChange={setPage}
            />
          ) : teamCount && <div className="mt-4">{teamCount}</div>}
        </>
      )}
    </div>
  );
}
