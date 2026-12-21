"use client";

import { useDeferredValue, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { DataTable, type Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Input, Select } from "@/components/ui/field";
import { Pagination } from "@/components/ui/pagination";
import { StatusBadge } from "@/components/ui/status-badge";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { fetchPositionDepartments, fetchPositions, type PositionRow } from "@/lib/positions-api";
import { AddPosition } from "./add-position";
import { PositionActionDialog, type Selection } from "./position-action";
import { CapacityDialog } from "./position-capacity";
import { ForecastControls, movementColumns } from "./position-forecast";
import { AssignmentTable } from "./position-assignments";
import styles from "./people.module.css";
import ui from "./workspace.module.css";

const defaults = { search: "", department: "", status: "", assigned: "" };

const columns: Column<PositionRow>[] = [
  { header: "Position", cell: (item) => (
    <div className={ui.identity}><strong>{item.title}</strong><span>{item.position_code}</span></div>
  ) },
  { header: "Department", cell: (item) => item.department_name ?? "Global" },
  { header: "Authorized", className: ui.metric, cell: (item) => item.authorized_headcount ?? "Not set" },
  { header: "Vacant", className: ui.metric, cell: (item) => item.vacant ?? "—" },
  { header: "Over capacity", className: ui.metric, cell: (item) =>
    item.over_capacity ? <strong>{item.over_capacity}</strong> : item.over_capacity ?? "—" },
  { header: "Status", cell: (item) => <StatusBadge status={item.is_active ? "active" : "inactive"} /> },
];

const forecastColumns: Column<PositionRow>[] = [
  ...columns.slice(0, 3),
  { header: "Staff today", className: ui.metric, cell: (row) => row.current_assignments },
  ...movementColumns,
  { header: "Status today", cell: (row) => <StatusBadge status={row.is_active ? "active" : "inactive"} /> },
];

interface RegisterProps {
  viewer: number;
  department: string;
  navigation: React.ReactNode;
  canForecast: boolean;
}

export function PositionRegister({ viewer, department, navigation, canForecast }: RegisterProps) {
  const [forecast, setForecast] = useState("");
  const projectOn = canForecast ? forecast : "";
  const [capacity, setCapacity] = useState<PositionRow | null>(null);
  const [selection, setSelection] = useState<Selection | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const actions: Column<PositionRow> = {
    header: "Actions",
    cell: (row) => (
      <div className={ui.rowActions}>
        <button type="button" aria-label={`Capacity for ${row.title} ${row.position_code}`}
          onClick={() => setCapacity(row)}>Capacity</button>
        {row.is_active && <button type="button" aria-label={`Edit ${row.title} ${row.position_code}`}
          onClick={() => setSelection({ row, action: "edit" })}>Edit</button>}
        <button type="button" className={row.is_active ? ui.stop : undefined}
          aria-label={`${row.is_active ? "Deactivate" : "Reactivate"} ${row.title} ${row.position_code}`}
          onClick={() => setSelection({ row, action: row.is_active ? "deactivate" : "reactivate" })}>
          {row.is_active ? "Deactivate" : "Reactivate"}
        </button>
      </div>
    ),
  };
  const [state, setState] = useState({ page: 1, filters: { ...defaults, department } });
  const { filters } = state;
  const delayed = useDeferredValue(state);
  const deferred = delayed.page === state.page ? delayed : state;
  const filtered = Object.values(filters).some(Boolean);
  const options = useQuery({
    queryKey: ["people", "position-departments", viewer],
    queryFn: ({ signal }) => fetchPositionDepartments(signal),
  });
  const query = useQuery({
    queryKey: ["people", "positions", viewer, deferred, projectOn],
    ...(projectOn ? { gcTime: 0, retry: false } : {}),
    queryFn: ({ signal }) => fetchPositions(deferred.page, deferred.filters, signal, projectOn),
  });
  const result = query.data;
  const asOf = result?.results[0]?.as_of;
  function change(key: keyof typeof filters, value: string) {
    setNotice(null);
    setState((old) => ({ page: 1, filters: { ...old.filters, [key]: value } }));
  }

  return (
    <div className={styles.directory}>
      <section aria-label="Position register" className={ui.register}>
        <header>
          <h1>Positions</h1>
          <span aria-live="polite">{result && `${result.count} ${result.count === 1 ? "position" : "positions"}`}</span>
          {asOf && <span className={ui.asOf}>As of {formatDate(asOf + "T12:00:00")}</span>}
          {!projectOn && <AddPosition departments={options.data?.departments} department={filters.department}
            onCreated={(row) => {
              setNotice(`Created ${row.title} (${row.position_code}) · ${row.department_name ?? "Global"}`);
              setState({ page: 1, filters: { ...defaults, search: row.position_code } });
            }} />}
        </header>
        {navigation}
        {canForecast && <ForecastControls asOf={asOf} applied={projectOn} onApply={(day) => {
          setNotice(null);
          setForecast(day);
          setState((old) => ({ ...old, page: 1 }));
        }} />}
        {capacity && (
          <CapacityDialog viewer={viewer} row={capacity} onDismiss={() => setCapacity(null)}
            onSaved={(revision) => {
              setNotice(`${capacity.title} (${capacity.position_code}) · Authorized headcount changed from ${capacity.authorized_headcount ?? "not set"} to ${revision.authorized_headcount ?? "not set"} · Revision ${revision.version}`);
              setCapacity(null);
            }} />
        )}
        {selection && (
          <PositionActionDialog {...selection} departments={options.data?.departments}
            onDismiss={() => setSelection(null)}
            onSaved={(row) => {
              const verb = { edit: "Updated", deactivate: "Deactivated", reactivate: "Reactivated" }[selection.action];
              setNotice(`${verb} ${row.title} (${row.position_code}) · ${row.department_name ?? "Global"}`);
              setSelection(null);
              setState((old) => ({ ...old, page: 1 }));
            }} />
        )}
        {notice && (
          <div className={ui.success} role="status">
            <span>{notice}</span>
            <Button variant="ghost" onClick={() => { setNotice(null); setState({ page: 1, filters: defaults }); }}>
              Show all positions
            </Button>
          </div>
        )}
        <div className={styles.filters}>
          <label>Search positions
            <Search size={16} aria-hidden="true" />
            <Input type="search" maxLength={120} placeholder="Title, code or department"
              value={filters.search} onChange={(e) => change("search", e.target.value)} />
          </label>
          <label>Department
            <Select value={filters.department} onChange={(e) => change("department", e.target.value)}>
              <option value="">All departments</option>
              <option value="global">Global positions</option>
              {filters.department && filters.department !== "global" &&
                !options.data?.departments.some((d) => String(d.id) === filters.department) &&
                <option value={filters.department}>Department #{filters.department}</option>}
              {options.data?.departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </Select>
          </label>
          <label>{projectOn ? "Status today" : "Status"}
            <Select value={filters.status} onChange={(e) => change("status", e.target.value)}>
              <option value="">All statuses</option><option value="active">Active</option>
              <option value="inactive">Inactive</option>
            </Select>
          </label>
          <label>{projectOn ? "Assignments today" : "Assignments"}
            <Select value={filters.assigned} onChange={(e) => change("assigned", e.target.value)}>
              <option value="">All positions</option><option value="yes">With staff</option>
              <option value="no">Without staff</option>
            </Select>
          </label>
          {filtered && <Button variant="ghost" onClick={() => { setNotice(null); setState({ page: 1, filters: defaults }); }}>Clear filters</Button>}
        </div>
        {options.isError && <p role="alert" className={ui.note}>Couldn’t load departments.{" "}
          <Button variant="secondary" onClick={() => void options.refetch()}>Retry</Button></p>}
        {query.isError ? (
          <EmptyState title={projectOn ? "Couldn’t load forecast" : "Couldn’t load positions"} description={firstError(query.error)}
            action={<Button onClick={() => void query.refetch()}>Try again</Button>} />
        ) : (
          <div aria-busy={query.isFetching} className={ui.table}>
            {!projectOn && result?.results.length ? (
              <AssignmentTable key={JSON.stringify(deferred)} rows={result.results} viewer={viewer}
                canForecast={canForecast} columns={columns} actions={actions} />
            ) : (
              <DataTable rows={result?.results} columns={projectOn ? forecastColumns : [...columns, actions]}
                rowKey={(item) => item.id} isLoading={query.isPending}
                emptyTitle={filtered ? "No matching positions" : "No positions yet"}
                emptyDescription={filtered ? "Try a different search or clear the filters." : undefined} />
            )}
          </div>
        )}
        {!!result?.count && <p className={ui.note}>Vacancies and overcapacity are shown only when authorized headcount is set.</p>}
        {result && (result.next || result.previous) && (
          <footer className={styles.footer}>
            <Pagination page={deferred.page} count={result.count} hasNext={!!result.next}
              hasPrevious={!!result.previous} noun="positions"
              onPageChange={(page) => setState({ page, filters })} />
          </footer>
        )}
      </section>
    </div>
  );
}
