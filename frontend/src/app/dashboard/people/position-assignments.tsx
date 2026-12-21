"use client";

import Link from "next/link";
import { Fragment, useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ChevronRight } from "lucide-react";
import type { Column } from "@/components/ui/data-table";
import { Button } from "@/components/ui/button";
import { Pagination } from "@/components/ui/pagination";
import { firstError } from "@/lib/errors";
import { fetchPositionAssignments, type PositionRow } from "@/lib/positions-api";
import ui from "./workspace.module.css";

const calendar = new Intl.DateTimeFormat("en-GB", {
  day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
});

function displayDate(day: string) {
  return calendar.format(new Date(day + "T00:00:00Z"));
}

interface Access {
  viewer: number;
  canForecast: boolean;
}

interface TableProps extends Access {
  rows: PositionRow[];
  columns: Column<PositionRow>[];
  actions: Column<PositionRow>;
}

export function AssignmentTable({ rows, columns, actions, viewer, canForecast }: TableProps) {
  const [expanded, setExpanded] = useState<number | null>(null);
  const occupied: Column<PositionRow> = {
    header: "Occupied", className: ui.metric,
    cell: (row) => {
      if (!row.current_assignments) return 0;
      const open = expanded === row.id;
      return (
        <button type="button" className={ui.occupiedLink} id={`occupants-${row.id}`}
          aria-expanded={open} aria-controls={open ? `staff-${row.id}` : undefined}
          aria-label={`${open ? "Hide" : "Show"} staff assigned to ${row.title} (${row.current_assignments})`}
          onClick={() => setExpanded(open ? null : row.id)}>
          {row.current_assignments}<ChevronDown size={16} aria-hidden="true" />
        </button>
      );
    },
  };
  const fields = [...columns.slice(0, 3), occupied, ...columns.slice(3), actions];
  return (
    <div className={ui.rosterTable}>
      <table aria-label="Positions and assigned staff">
        <thead><tr>{fields.map((field) => (
          <th key={field.header} scope="col" className={field.className}>{field.header}</th>
        ))}</tr></thead>
        <tbody>{rows.map((row) => {
          const open = expanded === row.id && row.current_assignments > 0;
          return (
            <Fragment key={row.id}>
              <tr className={open ? ui.selectedPosition : undefined}>
                {fields.map((field) => (
                  <td key={field.header} className={field.className}>{field.cell(row)}</td>
                ))}
              </tr>
              {open && (
                <tr className={ui.detailRow}>
                  <td colSpan={fields.length}>
                    <AssignedStaff row={row} viewer={viewer} canForecast={canForecast} />
                  </td>
                </tr>
              )}
            </Fragment>
          );
        })}</tbody>
      </table>
    </div>
  );
}

function AssignedStaff({ row, viewer, canForecast }: Access & { row: PositionRow }) {
  const [page, setPage] = useState(1);
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ["position-assignments", viewer, canForecast, row.id, page],
    queryFn: ({ signal }) => fetchPositionAssignments(row.id, page, signal),
    gcTime: 0,
    retry: false,
  });
  const result = query.data;
  useEffect(() => {
    if (result && result.count !== row.current_assignments) {
      void client.invalidateQueries({ queryKey: ["people", "positions", viewer] });
    }
  }, [client, result, row.current_assignments, viewer]);

  return (
    <div className={ui.staffPanel} id={`staff-${row.id}`} role="region"
      aria-label={`Staff assigned to ${row.title}`} aria-busy={query.isFetching}>
      {query.isPending ? <p role="status">Loading assignments…</p> : query.isError ? (
        <div role="alert">
          <p>{firstError(query.error)}</p>
          <Button onClick={() => page === 1 ? void query.refetch() : setPage(1)}>
            {page === 1 ? "Try again" : "Return to first page"}
          </Button>
        </div>
      ) : result?.count ? (
        <>
          <ul>{result.results.map((person) => (
            <li key={person.employee}>
              <div className={ui.staffMember}>
                <strong>{person.name}</strong>
                <span>Staff no. {person.staff_number}</span>
              </div>
              <dl>
                <div><dt>Assigned since</dt><dd>{displayDate(person.assigned_since)}</dd></div>
                <div><dt>Department</dt><dd>{person.department ?? "Unassigned"}</dd></div>
                <div><dt>Employment type</dt><dd>{person.employment_type}</dd></div>
                <div><dt>Status</dt><dd>{person.status}</dd></div>
              </dl>
              <Link href={`/dashboard/people/${person.employee}`} aria-label={`Personnel file for ${person.name}`}>
                Personnel file <ChevronRight size={17} aria-hidden="true" />
              </Link>
              {canForecast && person.next_move && person.move_date && (
                <p>Next position change · {person.next_move} on {displayDate(person.move_date)}</p>
              )}
            </li>
          ))}</ul>
          {(result.next || result.previous) && <Pagination page={page} count={result.count}
            hasNext={!!result.next} hasPrevious={!!result.previous} noun="employees" onPageChange={setPage} />}
        </>
      ) : <p>No employees currently hold this position.</p>}
    </div>
  );
}
