"use client";

import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { Button, buttonClass } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { DataTable, type Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Input, Select } from "@/components/ui/field";
import { PageHeader } from "@/components/ui/page-header";
import { Pagination } from "@/components/ui/pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import {
  APPLICANT_STAGES, fetchApplicants, fetchVacancies, fetchVacancyOptions, VACANCY_STATUSES, type Applicant, type Vacancy,
} from "@/lib/recruitment-api";
import { useCan } from "@/lib/use-can";

import { ApplicantEditor, ApplicationEmailEditor, VacancyEditor, vacancyOptionsKey } from "./editors";

type View = "vacancies" | "applicants";
type Editing = { view: "vacancies"; item?: Vacancy } | { view: "applicants"; item?: Applicant } | { view: "email" };

export default function RecruitmentPage() {
  const { can, ready } = useCan();
  const allowed = can("people.manage_recruitment");
  const [view, setView] = useState<View>("vacancies");
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [vacancy, setVacancy] = useState("");
  const [editing, setEditing] = useState<Editing>();
  const [notice, setNotice] = useState("");
  const deferredSearch = useDeferredValue(search);
  const client = useQueryClient();

  const vacancies = useQuery({
    queryKey: ["recruitment", "vacancies", page, deferredSearch, status],
    queryFn: ({ signal }) => fetchVacancies(page, deferredSearch, status, signal),
    enabled: allowed && view === "vacancies",
  });
  const applicants = useQuery({
    queryKey: ["recruitment", "applicants", page, deferredSearch, status, vacancy],
    queryFn: ({ signal }) => fetchApplicants(page, deferredSearch, status, vacancy, signal),
    enabled: allowed && view === "applicants",
  });
  const vacancyOptions = useQuery({
    queryKey: vacancyOptionsKey,
    queryFn: ({ signal }) => fetchVacancyOptions(signal),
    enabled: allowed && view === "applicants",
  });

  function clearFilters() {
    setSearch("");
    setStatus("");
    setVacancy("");
    setPage(1);
  }

  function changeView(value: View) {
    clearFilters();
    setView(value);
  }

  function saved(name: string) {
    clearFilters();
    setNotice(editing?.view === "vacancies" ? `Vacancy saved for ${name}.` : `Applicant saved for ${name}.`);
    setEditing(undefined);
    void client.invalidateQueries({ queryKey: ["recruitment"] });
  }

  const vacancyColumns: Column<Vacancy>[] = [
    {
      header: "Role",
      cell: (item) => (
        <>
          <p className="wrap-anywhere font-medium text-ink">{item.title}</p>
          <p className="text-xs text-muted">VAC-{item.id}</p>
          {item.department_name && <p className="text-xs text-muted lg:hidden">{item.department_name}</p>}
        </>
      ),
    },
    { header: "Department", className: "hidden lg:table-cell", cell: (item) => item.department_name || "Unassigned" },
    { header: "Closing date", className: "hidden md:table-cell", cell: (item) => item.closes_on ? formatDate(`${item.closes_on}T12:00:00`) : "No date set" },
    { header: "Status", cell: (item) => <StatusBadge status={item.status} /> },
    {
      header: "Action", cell: (item) => (
        <Button size="sm" variant="secondary" className="min-h-11" aria-label={`Edit vacancy ${item.title}`}
          onClick={() => setEditing({ view: "vacancies", item })}>Edit</Button>
      ),
    },
  ];

  const applicantColumns: Column<Applicant>[] = [
    {
      header: "Applicant",
      cell: (item) => (
        <>
          <p className="wrap-anywhere font-medium text-ink">{item.name}</p>
          <p className="wrap-anywhere text-xs text-muted lg:hidden">{item.vacancy_title || "Unassigned"}</p>
        </>
      ),
    },
    { header: "Vacancy", className: "hidden lg:table-cell", cell: (item) => item.vacancy_title || "Unassigned" },
    { header: "Source", className: "hidden lg:table-cell", cell: (item) => item.source === "email" ? "Email" : "Manual" },
    { header: "Stage", cell: (item) => <StatusBadge status={item.stage} /> },
    {
      header: "Action", cell: (item) => (
        <div className="flex flex-wrap gap-1">
          <Button size="sm" variant="secondary" className="min-h-11" aria-label={`Edit applicant ${item.name}`}
            onClick={() => setEditing({ view: "applicants", item })}>Edit</Button>
          {item.stage === "hired" && item.vacancy && can("people.hire") && (
            <Link href="/dashboard/people/new" className={buttonClass("secondary", "sm", "min-h-11")}>Hire employee</Link>
          )}
        </div>
      ),
    },
  ];

  const showingVacancies = view === "vacancies";
  const active = showingVacancies ? vacancies : applicants;
  const filtered = !!(deferredSearch.trim() || status || vacancy);
  const canAddApplicant = !!vacancyOptions.data?.length;

  return (
    <div className="mx-auto max-w-7xl p-4 sm:p-8">
      <PageHeader title="Recruitment" description="Manage vacancies and follow each applicant’s progress."
        actions={allowed && (
          <div className="flex flex-wrap gap-2">
            {!showingVacancies && <Button variant="secondary" className="min-h-11"
              onClick={() => setEditing({ view: "email" })}>Import email</Button>}
            <Button className="min-h-11" disabled={!showingVacancies && !canAddApplicant}
              onClick={() => setEditing(showingVacancies ? { view: "vacancies" } : { view: "applicants" })}>
              {showingVacancies ? "Add vacancy" : "Add applicant"}
            </Button>
          </div>
        )} />
      {notice && <p role="status" className="mb-3 text-sm text-green-800">{notice}</p>}
      {ready && !allowed ? <EmptyState title="You don’t have access to Recruitment" />
        : !ready ? <Skeleton className="h-28 w-full" /> : (
          <>
            <div role="group" aria-label="Recruitment views" className="mb-4 flex flex-wrap gap-2">
              <Button variant={showingVacancies ? "primary" : "secondary"} aria-pressed={showingVacancies}
                onClick={() => changeView("vacancies")}>Vacancies</Button>
              <Button variant={!showingVacancies ? "primary" : "secondary"} aria-pressed={!showingVacancies}
                onClick={() => changeView("applicants")}>Applicants</Button>
            </div>
            <Card className="p-3 sm:p-5">
              <div className="mb-4 flex flex-wrap gap-3">
                <Input type="search" aria-label={showingVacancies ? "Search vacancies" : "Search applicants"}
                  placeholder={showingVacancies ? "Search role or department" : "Search applicant or role"}
                  className="min-h-11 sm:w-64" value={search}
                  onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
                {!showingVacancies && (
                  <Select aria-label="Filter by vacancy" value={vacancy} className="min-h-11 sm:w-52"
                    onChange={(event) => { setVacancy(event.target.value); setPage(1); }}>
                    <option value="">All vacancies</option>
                    <option value="unassigned">Unassigned</option>
                    {vacancyOptions.data?.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
                  </Select>
                )}
                <Select aria-label={showingVacancies ? "Filter by status" : "Filter by stage"} value={status} className="min-h-11 sm:w-48"
                  onChange={(event) => { setStatus(event.target.value); setPage(1); }}>
                  <option value="">{showingVacancies ? "All statuses" : "All stages"}</option>
                  {Object.entries(showingVacancies ? VACANCY_STATUSES : APPLICANT_STAGES).map(([value, label]) => (
                    <option key={value} value={value}>{label}</option>
                  ))}
                </Select>
              </div>
              {active.isError || (!showingVacancies && vacancyOptions.isError) ? (
                <EmptyState title="Couldn’t load recruitment records"
                  description={firstError(active.error ?? vacancyOptions.error)}
                  action={<Button variant="secondary" onClick={() => {
                    if (active.isError) void active.refetch();
                    if (!showingVacancies && vacancyOptions.isError) void vacancyOptions.refetch();
                  }}>Try again</Button>} />
              ) : active.isPending ? <Skeleton className="h-28 w-full" />
                : !active.data?.results.length ? (
                  <EmptyState
                    title={filtered ? "No records match your filters" : showingVacancies ? "No vacancies yet" : "No applicants yet"}
                    action={filtered ? <Button variant="secondary" onClick={clearFilters}>Clear filters</Button>
                      : !showingVacancies && vacancyOptions.data?.length === 0 ? (
                        <Button variant="secondary" onClick={() => {
                          changeView("vacancies");
                          setEditing({ view: "vacancies" });
                        }}>Add a vacancy first</Button>
                      ) : undefined} />
                ) : showingVacancies ? (
                  <DataTable columns={vacancyColumns} rows={vacancies.data?.results} rowKey={(item) => item.id} />
                ) : (
                  <DataTable columns={applicantColumns} rows={applicants.data?.results} rowKey={(item) => item.id} />
                )}
              {active.data && (active.data.previous || active.data.next) && (
                <Pagination page={page} count={active.data.count} noun={showingVacancies ? "vacancies" : "applicants"}
                  hasPrevious={!!active.data.previous} hasNext={!!active.data.next} onPageChange={setPage} />
              )}
            </Card>
          </>
        )}
      {editing?.view === "vacancies" && <VacancyEditor item={editing.item} onClose={() => setEditing(undefined)} onSaved={saved} />}
      {editing?.view === "applicants" && <ApplicantEditor item={editing.item} onClose={() => setEditing(undefined)} onSaved={saved} />}
      {editing?.view === "email" && <ApplicationEmailEditor onClose={() => setEditing(undefined)}
        onImported={(item, alreadyImported) => {
          clearFilters();
          setEditing(undefined);
          setNotice(alreadyImported ? `This email was already imported for ${item.name}.`
            : item.vacancy ? `Application imported for ${item.name}.`
              : `Application imported for ${item.name}. Choose a vacancy to assign it.`);
          void client.invalidateQueries({ queryKey: ["recruitment", "applicants"] });
        }} />}
    </div>
  );
}
