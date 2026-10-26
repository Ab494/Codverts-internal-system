"use client";

import Link from "next/link";
import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { EMPLOYMENT_TYPE_LABELS, STATUS_STYLES, fetchTeam } from "@/lib/team-api";

const controlClass =
  "rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none";

function initials(name: string) {
  return name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join("");
}

export default function TeamPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [employmentType, setEmploymentType] = useState("");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["team", page, search, employmentType],
    queryFn: () => fetchTeam({ page, search, employment_type: employmentType }),
    placeholderData: keepPreviousData,
  });

  return (
    <div className="p-8">
      <div className="mb-6">
        <h1 className="text-xl font-semibold text-gray-900">Team</h1>
        <p className="mt-1 text-sm text-gray-500">
          Who is on the team, what they do, and which projects they support.
        </p>
      </div>

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <input
          type="text"
          placeholder="Search name, title, skill..."
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          className={`${controlClass} w-72`}
        />
        <select
          value={employmentType}
          onChange={(e) => {
            setEmploymentType(e.target.value);
            setPage(1);
          }}
          className={controlClass}
        >
          <option value="">All types</option>
          {Object.entries(EMPLOYMENT_TYPE_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </div>

      {isLoading && <p className="text-sm text-gray-500">Loading...</p>}
      {isError && <p className="text-sm text-red-600">Failed to load the team.</p>}

      {data && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {data.results.map((member) => (
              <Link
                key={member.id}
                href={`/dashboard/team/${member.id}`}
                className="block rounded-lg border border-gray-200 bg-white p-4 hover:border-gray-400"
              >
                <div className="flex items-start gap-3">
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-gray-900 text-sm font-medium text-white">
                    {initials(member.full_name)}
                  </div>
                  <div className="min-w-0">
                    <p className="truncate font-medium text-gray-900">{member.full_name}</p>
                    <p className="truncate text-sm text-gray-600">
                      {member.job_title || "No title"}
                    </p>
                    <p className="truncate text-xs text-gray-400">
                      {member.employee_id}
                      {member.department_name ? `, ${member.department_name}` : ""}
                    </p>
                  </div>
                </div>

                <div className="mt-3 flex flex-wrap gap-1">
                  {member.skills.slice(0, 4).map((skill) => (
                    <span
                      key={skill.id}
                      className="rounded-full bg-gray-100 px-2 py-0.5 text-xs text-gray-700"
                    >
                      {skill.name}
                    </span>
                  ))}
                  {member.skills.length > 4 && (
                    <span className="text-xs text-gray-400">+{member.skills.length - 4}</span>
                  )}
                  {member.skills.length === 0 && (
                    <span className="text-xs text-gray-400">No skills listed</span>
                  )}
                </div>

                <div className="mt-3 flex items-center justify-between text-xs text-gray-500">
                  <span className="truncate">
                    {member.supervisor_name
                      ? `Reports to ${member.supervisor_name}`
                      : "No supervisor set"}
                  </span>
                  <span
                    className={`ml-2 shrink-0 rounded-full px-2 py-0.5 font-medium ${
                      STATUS_STYLES[member.employment_status] ?? "bg-gray-100 text-gray-600"
                    }`}
                  >
                    {EMPLOYMENT_TYPE_LABELS[member.employment_type] ?? member.employment_type}
                  </span>
                </div>
              </Link>
            ))}
          </div>

          {data.results.length === 0 && (
            <p className="py-10 text-center text-sm text-gray-400">No team members found.</p>
          )}

          <div className="mt-6 flex items-center justify-between text-sm text-gray-600">
            <span>
              {data.count} {data.count === 1 ? "person" : "people"}, page {page}
            </span>
            <div className="flex gap-2">
              <button
                disabled={!data.previous}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded-md border border-gray-300 px-3 py-1 font-medium text-gray-700 hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-40"
              >
                Previous
              </button>
              <button
                disabled={!data.next}
                onClick={() => setPage((p) => p + 1)}
                className="rounded-md border border-gray-300 px-3 py-1 font-medium text-gray-700 hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}