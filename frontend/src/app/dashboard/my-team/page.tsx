"use client";

import { useDeferredValue, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { isAxiosError } from "axios";

import { Button } from "@/components/ui/button";
import { DataTable, type Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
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

  function changeSearch(value: string) {
    setSearch(value);
    setPage(1);
  }

  return (
    <div className="p-4 sm:p-8">
      <PageHeader title="My team" />
      {denied ? (
        <EmptyState title="You don’t have any current direct reports" />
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
            aria-label="Search direct reports"
            placeholder="Search by name, job title or department"
            className="mb-4 sm:w-80"
            value={search}
            onChange={(event) => changeSearch(event.target.value)}
          />
          {team.data?.count === 0 && deferredSearch.trim() ? (
            <EmptyState
              title="No direct reports match your search"
              action={<Button variant="secondary" onClick={() => changeSearch("")}>Clear search</Button>}
            />
          ) : (
            <DataTable
              columns={columns}
              rows={team.data?.results}
              rowKey={(report) => report.id}
              isLoading={team.isPending}
              emptyTitle="No current direct reports"
            />
          )}
          {!!team.data?.count && (
            <Pagination
              page={page}
              count={team.data.count}
              hasNext={!!team.data.next}
              hasPrevious={!!team.data.previous}
              noun={team.data.count === 1 ? "direct report" : "direct reports"}
              onPageChange={setPage}
            />
          )}
        </>
      )}
    </div>
  );
}
