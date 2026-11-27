"use client";

import { useState, type KeyboardEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { isAxiosError } from "axios";
import { Briefcase, Building2, Contact, LayoutGrid, Mail, UserRound } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { fetchMe } from "@/lib/auth";
import { cn } from "@/lib/cn";
import { firstError } from "@/lib/errors";
import { formatDate, initials } from "@/lib/format";
import { fetchMyProfile, type MyProfile } from "@/lib/self-service-api";
import { EMPLOYMENT_TYPE_LABELS } from "@/lib/team-api";

const tabs = [
  { id: "overview", label: "Overview", icon: LayoutGrid },
  { id: "employment", label: "Employment", icon: Briefcase },
  { id: "personal", label: "Personal info", icon: UserRound },
] as const;

type ProfileTab = (typeof tabs)[number]["id"];

function ProfileOverview({ person }: { person: MyProfile }) {
  const [tab, setTab] = useState<ProfileTab>("overview");
  const name = person.full_name.trim() || person.email;
  const department = person.department_name || "Unassigned";
  const employment = [
    ["Job title", person.job_title || "Unassigned"],
    ["Department", department],
    ["Employment type", EMPLOYMENT_TYPE_LABELS[person.employment_type] ?? person.employment_type],
    ["Supervisor", person.supervisor_name || "Unassigned"],
    ["Start date", person.date_hired ? formatDate(person.date_hired) : "Not on file"],
    ...(person.date_ended ? [["End date", formatDate(person.date_ended)]] : []),
  ];

  function moveTab(event: KeyboardEvent<HTMLDivElement>) {
    const current = tabs.findIndex((item) => item.id === tab);
    const offsets: Record<string, number> = {
      ArrowLeft: (current + tabs.length - 1) % tabs.length,
      ArrowRight: (current + 1) % tabs.length,
      Home: 0,
      End: tabs.length - 1,
    };
    const next = offsets[event.key];
    if (next === undefined) return;
    event.preventDefault();
    setTab(tabs[next].id);
    event.currentTarget.querySelectorAll("button")[next]?.focus();
  }

  return (
    <>
      <section
        aria-label="Profile summary"
        className="flex flex-wrap items-center gap-4 rounded-card border border-indigo-100 bg-linear-to-br from-slate-50 via-blue-50 to-indigo-200 p-5 shadow-card sm:gap-6 sm:p-7"
      >
        <div aria-hidden="true" className="flex size-16 shrink-0 items-center justify-center rounded-full bg-blue-200 text-2xl font-bold text-indigo-900 sm:size-24 sm:text-4xl">
          {initials(name)}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h2 className="wrap-anywhere text-xl font-semibold text-ink sm:text-2xl">{name}</h2>
            <StatusBadge status={person.employment_status} />
          </div>
          {person.job_title && <p className="mt-1 text-sm font-medium text-slate-700">{person.job_title}</p>}
          <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-sm text-slate-800">
            <li className="flex items-center gap-2"><Contact size={17} aria-hidden="true" />{person.employee_id}</li>
            <li className="flex min-w-0 items-center gap-2 wrap-anywhere"><Mail size={17} aria-hidden="true" className="shrink-0" />{person.email}</li>
            <li className="flex items-center gap-2"><Building2 size={17} aria-hidden="true" />{department}</li>
          </ul>
        </div>
      </section>

      <div role="tablist" aria-label="Profile sections" onKeyDown={moveTab}
        className="mt-5 flex flex-wrap gap-x-2 border-b border-line sm:mt-6 sm:gap-x-6">
        {tabs.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            id={`profile-tab-${id}`}
            type="button"
            role="tab"
            aria-selected={tab === id}
            aria-controls="profile-panel"
            tabIndex={tab === id ? 0 : -1}
            onClick={() => setTab(id)}
            className={cn(
              "inline-flex min-h-11 items-center gap-2 border-b-2 px-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-indigo-600 sm:px-4",
              tab === id ? "border-indigo-600 text-indigo-800" : "border-transparent text-slate-600 hover:text-ink",
            )}
          >
            <Icon size={18} aria-hidden="true" />
            {label}
          </button>
        ))}
      </div>

      <div id="profile-panel" role="tabpanel" tabIndex={0} aria-labelledby={`profile-tab-${tab}`}
        className={cn("mt-5 grid items-start gap-4", tab === "overview" && "xl:grid-cols-2")}>
        {tab !== "personal" && (
          <Card>
            <h3 className="flex items-center gap-2 font-semibold text-ink">
              <Briefcase size={19} aria-hidden="true" /> Employment details
            </h3>
            <dl className="mt-3 divide-y divide-line border-y border-line">
              {employment.map(([label, value]) => (
                <div key={label} className="grid grid-cols-2 gap-2 px-1 py-2.5 text-sm">
                  <dt className="text-muted">{label}</dt>
                  <dd className="min-w-0 wrap-anywhere font-medium text-ink">{value}</dd>
                </div>
              ))}
            </dl>
          </Card>
        )}
        {tab !== "employment" && (
          <Card>
            <h3 className="flex items-center gap-2 font-semibold text-ink">
              <Mail size={19} aria-hidden="true" /> Contact &amp; work info
            </h3>
            <dl className="mt-3 grid gap-3 border-t border-line pt-3 text-sm sm:grid-cols-2">
              {tab === "personal" && (
                <div className="sm:col-span-2">
                  <dt className="text-muted">Name</dt>
                  <dd className="mt-1 wrap-anywhere font-medium text-ink">{name}</dd>
                </div>
              )}
              <div className="min-w-0">
                <dt className="text-muted">Work email</dt>
                <dd className="mt-1 wrap-anywhere font-medium text-ink">{person.email}</dd>
              </div>
              <div>
                <dt className="text-muted">Employee ID</dt>
                <dd className="mt-1 font-medium text-ink">{person.employee_id}</dd>
              </div>
            </dl>
          </Card>
        )}
      </div>
    </>
  );
}

export default function MySpacePage() {
  const account = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const profile = useQuery({
    queryKey: ["self-service", account.data?.id, "profile"],
    queryFn: ({ signal }) => fetchMyProfile(signal),
    enabled: !!account.data,
    retry: (failureCount, error) =>
      !(isAxiosError(error) && error.response?.status === 404) && failureCount < 2,
  });

  const error = account.error ?? profile.error;
  const missingProfile = isAxiosError(error) && error.response?.status === 404 && !account.isError;

  return (
    <div className="mx-auto max-w-7xl p-4 sm:p-8">
      <PageHeader title="My details" description="View your profile and employment information." />
      {missingProfile ? (
        <EmptyState title="Your employee profile hasn’t been set up" description="Contact HR to get access to your details." />
      ) : error ? (
        <EmptyState
          title="Couldn’t load your details"
          description={firstError(error)}
          action={<Button variant="secondary" onClick={() => void (account.isError ? account.refetch() : profile.refetch())}>Try again</Button>}
        />
      ) : profile.data ? (
        <ProfileOverview person={profile.data} />
      ) : (
        <Skeleton className="h-40 w-full" />
      )}
    </div>
  );
}
