"use client";

import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { Button, buttonClass } from "@/components/ui/button";
import { DataTable, type Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Input, Select } from "@/components/ui/field";
import { ChevronRight, Plus, Search } from "lucide-react";
import { formatDate } from "@/lib/format";
import styles from "./people.module.css";
import { Pagination } from "@/components/ui/pagination";
import { StatusBadge } from "@/components/ui/status-badge";
import { firstError } from "@/lib/errors";
import { fetchDirectoryOptions, fetchPeople } from "@/lib/people-api";
import { EMPLOYMENT_TYPE_LABELS } from "@/lib/team-api";
import type { TeamMember } from "@/lib/types";
import { useCan } from "@/lib/use-can";

const columns: Column<TeamMember>[] = [
  {
    header: "Staff no.",
    className: styles.number,
    cell: (person) => person.employee_id,
  },
  {
    header: "Employee",
    cell: (person) => (
      <>
        <Link className={styles.name} aria-label={`Open personnel file for ${person.full_name || person.email}`} href={`/dashboard/people/${person.id}`}>
          {person.full_name || person.email}
        </Link>
        <small className={styles.mobileNumber}>{person.employee_id}</small>
        {person.job_title && <small className={styles.mobileJob}>{person.job_title}</small>}
      </>
    ),
  },
  { header: "Job title", className: styles.job, cell: (person) => person.job_title || <span className={styles.missing}>Unassigned</span> },
  { header: "Department", className: styles.department, cell: (person) => person.department_name || <span className={styles.missing}>Unassigned</span> },
  {
    header: "Type",
    className: styles.type,
    cell: (person) => EMPLOYMENT_TYPE_LABELS[person.employment_type] ?? person.employment_type,
  },
  { header: "Start date", className: styles.date, cell: (person) => formatDate(person.date_hired) },
  { header: "Status", cell: (person) => <StatusBadge status={person.employment_status} /> },
  {
    header: "Actions",
    className: styles.actions,
    cell: (person) => (
      <Link
        href={`/dashboard/people/${person.id}`}
        aria-label={`Personnel file for ${person.full_name || person.email}`}
      >
        Personnel file <ChevronRight size={15} aria-hidden="true" />
      </Link>
    ),
  },
];

const initialFilters = { search: "", department: "", employmentType: "", status: "" };

export default function PeoplePage() {
  const { ready, can } = useCan();
  const allowed = can("people.view_records");
  const hireAction = can("people.hire") && (
    <Link className={buttonClass("primary", "md", styles.hire)} href="/dashboard/people/new">
      <Plus size={17} aria-hidden="true" /> Hire employee
    </Link>
  );
  const [page, setPage] = useState(1);
  const [filters, setFilters] = useState(initialFilters);
  const deferredFilters = useDeferredValue(filters);
  const filtered = Object.values(filters).some((value) => value.trim() !== "");
  const options = useQuery({
    queryKey: ["people", "directory", "options"],
    queryFn: ({ signal }) => fetchDirectoryOptions(signal),
    enabled: allowed,
  });
  const query = useQuery({
    queryKey: ["people", "directory", page, deferredFilters],
    queryFn: ({ signal }) => fetchPeople(page, deferredFilters, signal),
    enabled: allowed,
  });

  if (!ready) return <p className="p-4 text-[0.8rem] text-muted">Loading staff records…</p>;
  if (!allowed) return <EmptyState title="You don’t have access to employee records" action={hireAction} />;

  function changeFilter(key: keyof typeof filters, value: string) {
    setFilters((current) => ({ ...current, [key]: value }));
    setPage(1);
  }

  function clearFilters() {
    setFilters(initialFilters);
    setPage(1);
  }

  return (
    <div className={styles.directory}>
      <section aria-label="Staff register">
        <header>
          <h1>Staff records</h1>
          <span aria-live="polite">
            {query.data && `${query.data.count} ${filtered
              ? (query.data.count === 1 ? "match" : "matches")
              : (query.data.count === 1 ? "employee" : "employees")}`}
          </span>
          {hireAction}
        </header>
        <div className={styles.filters}>
          <label>
            Search staff
            <Search size={16} aria-hidden="true" />
            <Input
              type="search"
              placeholder="Name, staff number or job title"
              value={filters.search}
              onChange={(event) => changeFilter("search", event.target.value)}
            />
          </label>
          <label>
            Department
            <Select
              disabled={!options.data}
              value={filters.department}
              onChange={(event) => changeFilter("department", event.target.value)}
            >
              <option value="">All departments</option>
              {options.data?.departments.map(({ id, name }) => (
                <option key={id} value={id}>{name}</option>
              ))}
            </Select>
          </label>
          <label>
            Employment type
            <Select value={filters.employmentType} onChange={(event) => changeFilter("employmentType", event.target.value)}>
              <option value="">All types</option>
              {Object.entries(EMPLOYMENT_TYPE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </Select>
          </label>
          <label>
            Status
            <Select
              disabled={!options.data}
              value={filters.status}
              onChange={(event) => changeFilter("status", event.target.value)}
            >
              <option value="">All statuses</option>
              {Object.entries(options.data?.statuses ?? {}).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </Select>
          </label>
          {filtered && <Button variant="ghost" onClick={clearFilters}>Clear filters</Button>}
        </div>
        {options.isError && (
          <div role="alert" className="flex flex-wrap items-center gap-2 px-4 pb-3 text-[0.8rem]">
            Couldn’t load department and status filters. {firstError(options.error)}
            <Button variant="secondary" size="sm" onClick={() => void options.refetch()}>Retry filters</Button>
          </div>
        )}

        {query.isError ? (
          <EmptyState
            title="Couldn’t load the directory"
            description={firstError(query.error)}
            action={<Button variant="secondary" onClick={() => void query.refetch()}>Try again</Button>}
          />
        ) : query.data?.count === 0 && filtered ? (
          <EmptyState
            title="No employees match your filters"
            description="Try a different search or clear the filters above."
          />
        ) : (
          <DataTable
            columns={columns}
            rows={query.data?.results}
            rowKey={(person) => person.id}
            isLoading={query.isPending}
            emptyTitle="No employee profiles yet"
          />
        )}

        {query.data && !!(query.data.next || query.data.previous) && (
          <footer className={styles.footer}>
            <Pagination
              page={page}
              count={query.data.count}
              hasNext={!!query.data.next}
              hasPrevious={!!query.data.previous}
              noun={query.data.count === 1 ? "employee" : "employees"}
              onPageChange={setPage}
            />
          </footer>
        )}
      </section>
    </div>
  );
}
