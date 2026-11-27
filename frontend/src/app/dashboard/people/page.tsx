"use client";

import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { Button, buttonClass } from "@/components/ui/button";
import { DataTable, type Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Input, Select } from "@/components/ui/field";
import { PageHeader } from "@/components/ui/page-header";
import { Pagination } from "@/components/ui/pagination";
import { StatusBadge } from "@/components/ui/status-badge";
import { firstError } from "@/lib/errors";
import { fetchPeople } from "@/lib/people-api";
import { EMPLOYMENT_TYPE_LABELS } from "@/lib/team-api";
import type { TeamMember } from "@/lib/types";
import { useCan } from "@/lib/use-can";

const columns: Column<TeamMember>[] = [
  {
    header: "Employee",
    cell: (person) => (
      <>
        <Link className="font-medium text-ink hover:underline" href={`/dashboard/people/${person.id}`}>
          {person.full_name || person.email}
        </Link>
        <p className="mt-0.5 text-xs text-muted">{person.employee_id}</p>
        {person.job_title && <p className="mt-0.5 text-xs text-muted sm:hidden">{person.job_title}</p>}
      </>
    ),
  },
  { header: "Job title", className: "hidden sm:table-cell", cell: (person) => person.job_title || "Unassigned" },
  { header: "Department", className: "hidden md:table-cell", cell: (person) => person.department_name || "Unassigned" },
  {
    header: "Employment type",
    className: "hidden lg:table-cell",
    cell: (person) => EMPLOYMENT_TYPE_LABELS[person.employment_type] ?? person.employment_type,
  },
  { header: "Status", cell: (person) => <StatusBadge status={person.employment_status} /> },
];

export default function PeoplePage() {
  const { ready, can } = useCan();
  const allowed = can("people.view_records");
  const hireAction = can("people.hire") && (
    <Link className={buttonClass()} href="/dashboard/people/new">Hire employee</Link>
  );
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [employmentType, setEmploymentType] = useState("");
  const deferredSearch = useDeferredValue(search);
  const query = useQuery({
    queryKey: ["people", "directory", page, deferredSearch, employmentType],
    queryFn: ({ signal }) => fetchPeople(page, deferredSearch, employmentType, signal),
    enabled: allowed,
  });

  if (ready && !allowed) return <EmptyState title="You don’t have access to employee records" action={hireAction} />;

  function clearFilters() {
    setSearch("");
    setEmploymentType("");
    setPage(1);
  }

  return (
    <div className="p-4 sm:p-8">
      <PageHeader title="People" actions={hireAction} />
      <div className="mb-4 flex flex-wrap gap-3">
        <Input
          type="search"
          className="sm:w-72"
          aria-label="Search employees"
          placeholder="Search by name, ID or job title"
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
            setPage(1);
          }}
        />
        <Select
          className="sm:w-48"
          aria-label="Employment type"
          value={employmentType}
          onChange={(event) => {
            setEmploymentType(event.target.value);
            setPage(1);
          }}
        >
          <option value="">All employment types</option>
          {Object.entries(EMPLOYMENT_TYPE_LABELS).map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </Select>
      </div>

      {query.isError ? (
        <EmptyState
          title="Couldn’t load the directory"
          description={firstError(query.error)}
          action={<Button variant="secondary" onClick={() => void query.refetch()}>Try again</Button>}
        />
      ) : query.data?.count === 0 && (deferredSearch.trim() || employmentType) ? (
        <EmptyState
          title="No employees match your filters"
          action={<Button variant="secondary" onClick={clearFilters}>Clear filters</Button>}
        />
      ) : (
        <DataTable
          columns={columns}
          rows={query.data?.results}
          rowKey={(person) => person.id}
          isLoading={!ready || query.isPending}
          emptyTitle="No employee profiles yet"
        />
      )}

      {query.data && query.data.count > 0 && (
        <Pagination
          page={page}
          count={query.data.count}
          hasNext={!!query.data.next}
          hasPrevious={!!query.data.previous}
          noun={query.data.count === 1 ? "employee" : "employees"}
          onPageChange={setPage}
        />
      )}
    </div>
  );
}
