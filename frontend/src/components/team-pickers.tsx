"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchAllTeam } from "@/lib/team-api";

const inputClass =
  "w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none";

export function useTeamPeople() {
  return useQuery({
    queryKey: ["team-all"],
    queryFn: fetchAllTeam,
    select: (rows) => rows.filter((m) => m.employment_status !== "terminated"),
  });
}

export function PersonSelect({
  value,
  onChange,
  emptyLabel = "Unassigned",
}: {
  value: string;
  onChange: (v: string) => void;
  emptyLabel?: string;
}) {
  const { data, isLoading } = useTeamPeople();
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} className={inputClass} disabled={isLoading}>
      <option value="">{emptyLabel}</option>
      {data?.map((m) => (
        <option key={m.id} value={m.user}>
          {m.full_name}
          {m.job_title ? `, ${m.job_title}` : ""}
        </option>
      ))}
    </select>
  );
}

export function DeveloperPicker({
  value,
  onChange,
}: {
  value: number[];
  onChange: (ids: number[]) => void;
}) {
  const { data, isLoading, isError } = useTeamPeople();
  if (isLoading) return <p className="text-sm text-gray-500">Loading team…</p>;
  if (isError || !data) return <p className="text-sm text-red-600">Could not load the team.</p>;
  if (data.length === 0) return <p className="text-sm text-gray-500">No team members yet.</p>;

  function toggle(id: number) {
    onChange(value.includes(id) ? value.filter((v) => v !== id) : [...value, id]);
  }

  return (
    <div className="max-h-40 space-y-1 overflow-y-auto rounded-md border border-gray-300 p-2">
      {data.map((m) => (
        <label key={m.id} className="flex cursor-pointer items-center gap-2 rounded px-2 py-1 text-sm hover:bg-gray-50">
          <input type="checkbox" checked={value.includes(m.user)} onChange={() => toggle(m.user)} />
          <span className="text-gray-900">{m.full_name}</span>
          <span className="text-xs text-gray-500">{m.job_title || m.specialization}</span>
        </label>
      ))}
    </div>
  );
}
