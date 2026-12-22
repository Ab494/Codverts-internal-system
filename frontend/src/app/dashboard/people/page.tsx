"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { DocumentsPage } from "@/components/people-documents/documents-page";
import { fetchMe } from "@/lib/auth";
import { Departments, StatutoryFields } from "./staff-resources";
import { ApprovalSettings } from "./approval-settings";
import { ChangeRegister } from "./change-register";
import { PositionRegister } from "./position-register";
import workspace from "./workspace.module.css";
import { Suspense, useDeferredValue, useState } from "react";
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
  return (
    <Suspense fallback={<p className="p-5 text-sm">Loading People…</p>}>
      <PeopleWorkspace />
    </Suspense>
  );
}

function PeopleWorkspace() {
  const params = useSearchParams();
  const { ready, can } = useCan();
  const account = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  if (account.isError) return <EmptyState title="Couldn’t load your account"
    action={<Button onClick={() => void account.refetch()}>Try again</Button>} />;
  if (!ready || !account.data) return <p className="p-5 text-sm">Loading People…</p>;
  const manageRoute = can("people.manage_approval_flows");
  if (!can("people.view_records") && manageRoute && params.get("tab") === "changes") {
    return <ApprovalSettings key={account.data.id} viewer={account.data.id} />;
  }
  if (!can("people.view_records")) return <StaffRecords viewer={account.data.id} department="" />;

  const documents = can("people.view_documents") || can("people.manage_documents")
    || can("people.view_contracts") || can("people.manage_contracts");
  const positions = can("people.manage_positions");
  const canForecast = can("people.view_employment_requests");
  const reviewer = can("people.approve_employment_changes");
  const editor = can("people.edit_records");
  const changes = editor || reviewer || canForecast;
  const statutory = can("people.view_sensitive_ids");
  const tabs = [
    { key: "staff", label: "Staff records", visible: true },
    { key: "documents", label: "Staff documents", visible: documents },
    { key: "statutory", label: "Statutory fields", visible: statutory },
    { key: "departments", label: "Departments", visible: true },
    { key: "positions", label: "Positions", visible: positions },
    { key: "changes", label: "Employment changes", visible: changes || manageRoute },
  ].filter((item) => item.visible);
  const selected = params.get("tab") || "staff";
  const tab = tabs.find((item) => item.key === selected)?.key;
  const raw = params.get("department") || "";
  const department = /^[1-9]\d{0,17}$/.test(raw) ? raw : "";
  const viewer = account.data.id;

  const navigation = (
      <nav aria-label="Staff administration" className={workspace.tabs}>
        {tabs.map((item) => (
          <Link key={item.key} aria-current={item.key === tab ? "page" : undefined}
            href={item.key === "staff" ? "/dashboard/people" : `/dashboard/people?tab=${item.key}`}
            scroll={false}>
            {item.label}
          </Link>
        ))}
      </nav>
  );
  return (
    <div className={workspace.frame} key={viewer}>
      {tab !== "staff" && tab !== "positions" && tab !== "changes" && navigation}
      {!tab && <EmptyState title="This section is unavailable"
        action={<Link href="/dashboard/people">Back to staff records</Link>} />}
      {tab === "staff" && <StaffRecords viewer={viewer} navigation={navigation} key={department} department={department} />}
      {tab === "documents" && <div className={workspace.documents}><DocumentsPage scope="hr" /></div>}
      {tab === "statutory" && <StatutoryFields viewer={viewer} />}
      {tab === "departments" && <Departments viewer={viewer} positions={positions} />}
      {tab === "changes" && !changes && manageRoute && <>{navigation}<ApprovalSettings viewer={viewer} /></>}
      {tab === "changes" && changes && <ChangeRegister manageRoute={manageRoute} key={`changes-${editor}-${reviewer}-${canForecast}`}
        viewer={viewer} editor={editor} reviewer={reviewer} oversight={canForecast} navigation={navigation} />}
      {tab === "positions" && <PositionRegister canForecast={canForecast} navigation={navigation} key={`positions-${department}-${canForecast}`} viewer={viewer} department={department} />}
    </div>
  );
}

function StaffRecords({ department, viewer, navigation }: { department: string; viewer: number; navigation?: React.ReactNode }) {
  const { ready, can } = useCan();
  const allowed = can("people.view_records");
  const hireAction = can("people.hire") && (
    <Link className={buttonClass("primary", "md", styles.hire)} href="/dashboard/people/new">
      <Plus size={17} aria-hidden="true" /> Hire employee
    </Link>
  );
  const [page, setPage] = useState(1);
  const [filters, setFilters] = useState({ ...initialFilters, department });
  const deferredFilters = useDeferredValue(filters);
  const filtered = Object.values(filters).some((value) => value.trim() !== "");
  const options = useQuery({
    queryKey: ["people", "departments", viewer],
    queryFn: ({ signal }) => fetchDirectoryOptions(signal),
    enabled: allowed,
  });
  const query = useQuery({
    queryKey: ["people", "directory", viewer, page, deferredFilters],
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
        {navigation}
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
              {filters.department && !options.data?.departments.some((d) => String(d.id) === filters.department) &&
                <option value={filters.department}>Department #{filters.department}</option>}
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
