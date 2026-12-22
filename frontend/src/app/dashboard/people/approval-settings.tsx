"use client";

import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/field";
import { apiClient } from "@/lib/api-client";
import { firstError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import styles from "./approval-settings.module.css";

interface Person { id: number; label: string }
interface Route {
  id: number;
  primary: Person;
  alternate: Person | null;
  configured_by: Person;
  created_at: string;
}
interface Settings { candidates: Person[]; history: Route[] }
const endpoint = "/people/employment-approval-route/";

export function ApprovalSettings({ viewer }: { viewer: number }) {
  const [notice, setNotice] = useState("");
  const query = useQuery({
    queryKey: ["employment-route", viewer],
    queryFn: async ({ signal }) => (await apiClient.get<Settings>(endpoint, {
      params: { settings: 1 }, signal,
    })).data,
    gcTime: 0, retry: false, refetchOnWindowFocus: false, refetchOnReconnect: false,
  });
  return (
    <section className={styles.panel} aria-label="Employment approval settings">
      <h2>Employment change approvals</h2>
      {notice && <p role="status">{notice}</p>}
      {query.isError ? <div role="alert">{firstError(query.error)}{" "}
        <Button variant="secondary" onClick={() => void query.refetch()}>Retry</Button></div>
        : query.isFetching || !query.data ? <p>Loading approval settings…</p>
        : <RouteEditor data={query.data} reload={(message) => {
          setNotice(message);
          void query.refetch();
        }} />}
    </section>
  );
}

function RouteEditor({ data, reload }: { data: Settings; reload: (message: string) => void }) {
  const [current, ...previous] = data.history;
  const original = String(current?.primary.id ?? "");
  const backup = String(current?.alternate?.id ?? "");
  const [primary, setPrimary] = useState(original);
  const [alternate, setAlternate] = useState(backup);
  const eligible = (id: string) => data.candidates.some((item) => String(item.id) === id);
  const valid = eligible(primary) && (!alternate || (alternate !== primary && eligible(alternate)));
  const changed = original !== primary || backup !== alternate;
  const save = useMutation({
    mutationFn: () => apiClient.post(endpoint, {
      primary: Number(primary), alternate: alternate ? Number(alternate) : null,
      expected_route: current?.id ?? 0,
    }),
    retry: false,
    onSuccess: () => reload("Approval settings saved for new submissions."),
  });

  function options(saved: Person | null, exclude: string) {
    return <>
      {saved && !eligible(String(saved.id)) &&
        <option disabled value={saved.id}>{saved.label} (no longer eligible)</option>}
      {data.candidates.map((item) => <option key={item.id} value={item.id}
        disabled={String(item.id) === exclude}>{item.label}</option>)}
    </>;
  }

  return <>
    <p>{current ? <>Current route · <strong>{current.primary.label}</strong>
      {current.alternate && <> · Alternate {current.alternate.label}</>}
      {" · "}Set by {current.configured_by.label} on {formatDateTime(current.created_at)}</>
      : "No route configured. Choose a primary approver to enable submissions."}</p>
    <p>New submissions go to the primary approver. If they requested the change or are the employee,
      the alternate must be independent. Existing submissions keep their reviewer.</p>
    {!data.candidates.length ? <p role="alert">No eligible approvers. Check active accounts for both
      View records and Decide assigned employment change requests permissions.</p> : <>
      <div className={styles.fields}>
        <label>Primary approver
          <Select value={primary} disabled={save.isPending} onChange={(event) => {
            const id = event.target.value;
            setPrimary(id);
            if (id === alternate) setAlternate("");
          }}>
            <option value="">Choose approver</option>
            {options(current?.primary, "")}
          </Select>
        </label>
        <label>Alternate approver
          <Select value={alternate} disabled={save.isPending} onChange={(event) => setAlternate(event.target.value)}>
            <option value="">No alternate</option>
            {options(current?.alternate, primary)}
          </Select>
        </label>
        <Button disabled={!valid || !changed || save.isPending || save.isError}
          onClick={() => save.mutate()}>{save.isPending ? "Saving…" : "Save settings"}</Button>
      </div>
      {!alternate && primary && <p>Without an alternate, requests involving the primary approver will be blocked.</p>}
      {save.isError && <p role="alert">{firstError(save.error)}</p>}
    </>}
    <div className={styles.links}>
      <Button variant="secondary" disabled={save.isPending} onClick={() => reload("")}>
        {changed ? "Discard edits and reload" : "Reload settings"}
      </Button>
      {previous.length > 0 && <details>
        <summary>Recent previous routes ({previous.length})</summary>
        {previous.map((entry) => <p key={entry.id}>{formatDateTime(entry.created_at)}
          {" · "}Primary {entry.primary.label} · Alternate {entry.alternate?.label ?? "None"}
          {" · "}Set by {entry.configured_by.label}</p>)}
      </details>}
    </div>
  </>;
}
