"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Pagination } from "@/components/ui/pagination";
import { fetchDirectoryOptions, fetchMaskedIdentifiers, fetchPeople, IDENTIFIER_LABELS } from "@/lib/people-api";
import { fetchPositionDepartments } from "@/lib/positions-api";
import type { TeamMember } from "@/lib/types";
import ui from "./workspace.module.css";

export function Departments({ viewer, positions }: { viewer: number; positions: boolean }) {
  const [search, setSearch] = useState("");
  const query = useQuery({
    queryKey: ["people", positions ? "position-departments" : "departments", viewer],
    queryFn: async ({ signal }) => positions ? fetchPositionDepartments(signal) : fetchDirectoryOptions(signal),
  });
  const rows = query.data?.departments.filter((d) =>
    d.name.toLowerCase().includes(search.trim().toLowerCase()));
  return (
    <section className={ui.resources}>
      <h1>Departments</h1>
      <label>Search departments
        <Input type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
      </label>
      {query.isPending ? <p>Loading departments…</p> : query.isError ? (
        <p role="alert">Couldn’t load departments. <Button onClick={() => void query.refetch()}>Retry</Button></p>
      ) : rows?.length ? (
        <ul>{rows.map((d) => (
          <li key={d.id}>
            <strong>{d.name}</strong>
            <Link href={`/dashboard/people?department=${d.id}`}>Staff records</Link>
            {positions && <Link href={`/dashboard/people?tab=positions&department=${d.id}`}>Positions</Link>}
          </li>
        ))}</ul>
      ) : <p>No departments found.</p>}
    </section>
  );
}

const fields = ["national_id", "kra_pin", "nssf_number", "sha_number"] as const;

function MaskedFields({ viewer, employee }: { viewer: number; employee: number }) {
  const query = useQuery({
    queryKey: ["people", "statutory", viewer, employee],
    queryFn: async ({ signal }) => {
      const masked = await fetchMaskedIdentifiers(String(employee), signal);
      return fields.map((field) => ({ label: IDENTIFIER_LABELS[field], value: masked[field] }));
    },
    gcTime: 0,
    retry: false,
    refetchOnWindowFocus: false,
  });
  if (query.isPending) return <p>Loading masked fields…</p>;
  if (query.isError) return <p role="alert">Couldn’t load statutory fields.{" "}
    <Button onClick={() => void query.refetch()}>Retry</Button></p>;
  return (
    <dl>{query.data.map(({ label, value }) => (
      <div key={label}><dt>{label}</dt><dd>{value || "Not recorded"}</dd></div>
    ))}</dl>
  );
}

export function StatutoryFields({ viewer }: { viewer: number }) {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [person, setPerson] = useState<TeamMember | null>(null);
  const term = search.trim();
  const query = useQuery({
    queryKey: ["people", "staff-search", viewer, page, term],
    queryFn: ({ signal }) => fetchPeople(page, {
      search: term, department: "", employmentType: "", status: "",
    }, signal),
    enabled: !!term && !person,
    gcTime: 0,
  });
  const result = query.data;
  return (
    <section className={ui.resources}>
      <h1>Statutory fields</h1>
      <label>Search by name or staff number
        <Input type="search" value={search} onChange={(event) => {
          setSearch(event.target.value);
          setPage(1);
          setPerson(null);
        }} />
      </label>
      {person ? (
        <div>
          <div className={ui.row}>
            <strong>{person.full_name || person.email} · {person.employee_id}</strong>
            <Link href={`/dashboard/people/${person.id}`}>Personnel file</Link>
            <Button variant="secondary" onClick={() => setPerson(null)}>Back to results</Button>
          </div>
          <MaskedFields viewer={viewer} employee={person.id} />
        </div>
      ) : !term ? <p>Find an employee to view their masked identifiers.</p>
        : query.isPending ? <p>Searching…</p>
        : query.isError ? <p role="alert">Search failed. <Button onClick={() => void query.refetch()}>Retry</Button></p>
        : result?.count ? (
          <>
            <ul>{result.results.map((item) => (
              <li key={item.id}>
                <strong>{item.full_name || item.email} · {item.employee_id}</strong>
                <Button variant="secondary" onClick={() => setPerson(item)}>View masked fields</Button>
              </li>
            ))}</ul>
            {(result.next || result.previous) && <Pagination page={page} count={result.count}
              hasNext={!!result.next} hasPrevious={!!result.previous} noun="employees" onPageChange={setPage} />}
          </>
        ) : <p>No matching employees.</p>}
    </section>
  );
}
