"use client";

import Link from "next/link";
import { use, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";

import { Button, buttonClass } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { fetchMe } from "@/lib/auth";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import {
  fetchMaskedIdentifiers,
  fetchPeopleProfile,
  type PeopleProfile,
} from "@/lib/people-api";
import { EMPLOYMENT_TYPE_LABELS } from "@/lib/team-api";
import { useCan } from "@/lib/use-can";

import { EmploymentHistory } from "./employment-history";
import { NextOfKin } from "./next-of-kin";
import { PersonalDetailsPanel } from "./personal-details";
import { PersonnelFiles } from "./personnel-files";
import { PrivateIdentifiers } from "./private-identifiers";

const sections = ["Overview", "Employment history", "Documents", "Contracts", "Bank and IDs"] as const;
type Section = (typeof sections)[number];

function Facts({ items }: { items: string[][] }) {
  return (
    <dl className="grid grid-cols-1 gap-x-5 gap-y-4 sm:grid-cols-2">
      {items.map(([label, value]) => (
        <div key={label} className="min-w-0">
          <dt className="text-[0.85rem] text-muted">{label}</dt>
          <dd className="mt-1 text-[0.9rem] font-medium text-ink [overflow-wrap:anywhere]">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Overview({ person, birth }: { person: PeopleProfile; birth?: string | null }) {
  return (
    <Card className="rounded-[10px] shadow-none">
      <div className="grid gap-6 xl:grid-cols-[2fr_1fr]">
        <section>
          <h2 className="mb-4 text-[1.2rem] font-semibold">Employment</h2>
          <Facts items={[
            ["Job title", person.job_title || "Unassigned"],
            ["Department", person.department_name || "Unassigned"],
            ["Supervisor", person.supervisor_name || "Unassigned"],
            ["Employment type", EMPLOYMENT_TYPE_LABELS[person.employment_type] ?? person.employment_type],
            ["Start date", person.date_hired ? formatDate(person.date_hired) : "Not on file"],
            ...(person.date_ended ? [["End date", formatDate(person.date_ended)]] : []),
          ]} />
        </section>
        <section className="min-w-0 border-t border-line pt-5 xl:border-t-0 xl:border-l xl:pt-0 xl:pl-6">
          <h2 className="mb-4 text-[1.2rem] font-semibold">Contact</h2>
          <dl className="grid gap-4 text-[0.9rem] [overflow-wrap:anywhere]">
            <div>
              <dt className="mb-1 text-[0.85rem] text-muted">Work email</dt>
              <dd className="font-medium">{person.email || "Not on file"}</dd>
            </div>
            <div>
              <dt className="mb-1 text-[0.85rem] text-muted">Phone</dt>
              <dd className="font-medium">{person.phone || "Not on file"}</dd>
            </div>
            {birth !== undefined && (
              <div>
                <dt className="mb-1 text-[0.85rem] text-muted">Date of birth</dt>
                <dd className="font-medium">{birth ? formatDate(`${birth}T12:00:00`) : "Not on file"}</dd>
              </div>
            )}
          </dl>
        </section>
      </div>
    </Card>
  );
}

function BankAndIds({ id, canReveal }: { id: string; canReveal: boolean }) {
  const identifiers = useQuery({
    queryKey: ["people", id, "identifiers"],
    queryFn: ({ signal }) => fetchMaskedIdentifiers(id, signal),
  });
  if (identifiers.isPending) return <Skeleton className="h-40 w-full" />;
  if (identifiers.isError) return (
    <EmptyState
      title="Couldn’t load bank and ID details"
      description={firstError(identifiers.error)}
      action={<Button variant="secondary" onClick={() => void identifiers.refetch()}>Try again</Button>}
    />
  );
  return (
    <div className="[&_dt]:text-[0.85rem] [&_dd]:text-[0.9rem] [&_h2]:text-[1.2rem] [&_p]:text-[0.9rem]">
      <PrivateIdentifiers id={id} identifiers={identifiers.data} canReveal={canReveal} />
    </div>
  );
}

function EmployeeProfile({ id }: { id: string }) {
  const { ready, can } = useCan();
  const [selected, setSection] = useState<Section>("Overview");
  const allowed = can("people.view_records");
  const account = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const canReadPersonal = can("people.view_personal_details");
  const canEditPersonal = can("people.manage_personal_details");
  const canReveal = can("people.view_sensitive_ids");
  const canContracts = can("people.view_contracts") || can("people.manage_contracts");
  const canDocuments = can("people.view_documents") || can("people.manage_documents");
  const visibleSections = sections.filter((label) => {
    if (label === "Contracts") return canContracts;
    if (label === "Documents") return canDocuments || canContracts;
    return true;
  });
  const section = visibleSections.includes(selected) ? selected : "Overview";
  const { data: person, isPending, isError, error, refetch } = useQuery({
    queryKey: ["people", id, "profile"],
    queryFn: ({ signal }) => fetchPeopleProfile(id, signal),
    enabled: ready && allowed,
  });

  if (!ready) return <Skeleton className="h-40 w-full" />;
  if (!allowed) return <EmptyState title="You don’t have access to this profile" />;

  return (
    <div className="mx-auto max-w-[1400px] p-4 sm:p-6">
      <Link href="/dashboard/people" className={buttonClass("ghost", "sm", "-ml-3 mb-3 text-[0.9rem] text-brand-800")}>
        <ArrowLeft size={17} aria-hidden="true" /> Staff records
      </Link>
      {isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : isError ? (
        <EmptyState
          title="Couldn’t load the employee profile"
          description={firstError(error)}
          action={<Button variant="secondary" onClick={() => void refetch()}>Try again</Button>}
        />
      ) : (
        <>
          <header className="mb-5">
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="min-w-0 text-[1.6rem] font-semibold leading-tight tracking-tight [overflow-wrap:anywhere]">
                {person.full_name || person.email}
              </h1>
              <StatusBadge status={person.employment_status} />
            </div>
            <p className="mt-1 text-[0.9rem] text-muted">Personnel file · Staff no. {person.employee_id}</p>
          </header>
          <div role="group" aria-label="Personnel file sections" className="mb-5 flex flex-wrap gap-x-5 border-b border-line">
            {visibleSections.map((label) => (
              <button
                type="button"
                key={label}
                aria-pressed={section === label}
                onClick={() => setSection(label)}
                className={`min-h-[48px] cursor-pointer border-b-2 text-[0.9rem] font-medium focus-visible:outline-brand-600 ${section === label
                  ? "border-brand-700 text-brand-800"
                  : "border-transparent text-gray-600 hover:text-ink"}`}
              >
                {label}
              </button>
            ))}
          </div>
          {section === "Overview" && (
            <PersonalDetailsPanel
              key={`personal-details:${account.data?.id}:${id}:${canReadPersonal}:${canEditPersonal}`}
              id={id}
              canRead={!!account.data && canReadPersonal}
              canEdit={!!account.data && canEditPersonal}
              renderOverview={(birth) => <Overview person={person} birth={birth} />}
            />
          )}
          {section === "Overview" && account.data && can("people.view_next_of_kin") && (
            <NextOfKin
              key={`next-of-kin:${account.data.id}:${id}:${can("people.manage_next_of_kin")}:${canReadPersonal}`}
              id={id}
              canEdit={can("people.manage_next_of_kin")}
              canCopy={canReadPersonal}
            />
          )}
          {section === "Employment history" && <EmploymentHistory id={id} viewer={account.data?.id} employee={(person.full_name || person.email) + " · " + person.employee_id} />}
          {(section === "Documents" || section === "Contracts") && (
            <PersonnelFiles
              key={`${id}:${section}:${canDocuments}:${canContracts}:${can("people.manage_documents")}:${can("people.manage_contracts")}`}
              section={section}
              person={person}
            />
          )}
          {section === "Bank and IDs" && <BankAndIds key={String(canReveal)} id={id} canReveal={canReveal} />}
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
