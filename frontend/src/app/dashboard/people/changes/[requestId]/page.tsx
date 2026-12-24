"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { apiClient } from "@/lib/api-client";
import { fetchMe } from "@/lib/auth";
import { changeKinds } from "@/lib/employment-change-api";
import { firstError } from "@/lib/errors";
import type { PaginatedResponse } from "@/lib/types";
import { useCan } from "@/lib/use-can";
import { states, type Row } from "../../change-register";
import { RequestPanel } from "../../request-panel";
import css from "../../request-panel.module.css";

export default function RequestPage() {
  const { requestId } = useParams<{ requestId: string }>();
  const { ready, can } = useCan();
  const account = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const editor = can("people.edit_records");
  const reviewer = can("people.approve_employment_changes");
  const oversight = can("people.view_employment_requests");
  const allowed = can("people.view_records") && (editor || reviewer || oversight);
  const valid = /^[1-9]\d*$/.test(requestId) && Number.isSafeInteger(Number(requestId));
  return (
    <div className={css.page}>
      <Link className={css.back} href="/dashboard/people?tab=changes">
        <ArrowLeft size={18} aria-hidden="true" /> Back to employment changes
      </Link>
      {account.isError ? <EmptyState title="Could not load your account"
        action={<Button onClick={() => void account.refetch()}>Try again</Button>} />
        : !ready || !account.data ? <p role="status">Loading…</p>
        : !valid || !allowed ? <EmptyState title="Request unavailable" />
        : <Request key={[account.data.id, requestId, editor, reviewer, oversight].join(":")}
          viewer={account.data.id} id={Number(requestId)} editor={editor} />}
    </div>
  );
}

function Request({ viewer, id, editor }: { viewer: number; id: number; editor: boolean }) {
  const [notice, setNotice] = useState("");
  const query = useQuery({
    queryKey: ["people", "employment-changes", "request", viewer, id, editor],
    queryFn: async ({ signal }) => {
      const { data } = await apiClient.get<PaginatedResponse<Row>>("/people/employment-changes/", {
        params: { request_id: id }, signal,
      });
      return data.results.find((item) => item.request_id === id) ?? null;
    },
    retry: false, gcTime: 0, refetchOnWindowFocus: false,
  });
  if (notice) return <div className={css.sheet}>
    <p role="status" className={css.notice}>{notice}</p>
    <Button variant="secondary" disabled={query.isFetching} onClick={() => {
      void query.refetch().then(() => setNotice(""));
    }}>View updated request</Button>
  </div>;
  if (query.isPending) return <p role="status">Loading request…</p>;
  if (query.isError) return <EmptyState title="Could not load request" description={firstError(query.error)}
    action={<Button onClick={() => void query.refetch()}>Try again</Button>} />;
  const row = query.data;
  if (!row) return <EmptyState title="Request unavailable"
    description="This request may have changed or you may no longer have access." />;
  const [label, tone] = states[row.state];
  return (
    <article className={css.sheet}>
      <header className={css.heading}>
        <h1>{changeKinds[row.kind]} <span>· {row.reference}</span></h1>
        <Badge solid tone={tone}>{label}</Badge>
      </header>
      <dl className={css.facts}>
        <div><dt>Employee</dt><dd><Link href={`/dashboard/people/${row.employee}`}>
          {row.employee_name || row.staff_number}</Link></dd></div>
        <div><dt>Staff number</dt><dd>{row.staff_number}</dd></div>
        <div><dt>Requested by</dt><dd>{row.requester_name || "Name unavailable"}</dd></div>
        <div><dt>Revision</dt><dd>{row.number}</dd></div>
      </dl>
      <RequestPanel key={row.number + ":" + row.state} row={row} viewer={viewer} editor={editor} done={setNotice} />
    </article>
  );
}
