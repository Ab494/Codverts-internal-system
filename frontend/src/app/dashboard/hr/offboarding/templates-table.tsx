"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useDeferredValue, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MoreHorizontal } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import { Pagination } from "@/components/ui/pagination";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiClient } from "@/lib/api-client";
import { firstError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import type { PaginatedResponse } from "@/lib/types";
import { endpoint, type TemplateRow } from "./types";

const templatePath = "/dashboard/hr/offboarding/templates/";

export function OffboardingTemplates({ onAssign, onCreate }: {
  onAssign: (id: number) => void;
  onCreate: () => void;
}) {
  const cache = useQueryClient();
  const router = useRouter();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [confirmation, setConfirmation] = useState<{ row: TemplateRow; action: "duplicate" | "archive" }>();
  const [message, setMessage] = useState("");
  const query = useDeferredValue(search.trim());
  const templates = useQuery({
    queryKey: ["offboarding", "template-register", page, query, status],
    queryFn: async ({ signal }) => (await apiClient.get<PaginatedResponse<TemplateRow>>(endpoint + "template-register/", {
      signal, params: { page, search: query || undefined, status: status || undefined },
    })).data,
  });
  const save = useMutation({
    mutationFn: async (form: FormData) => {
      if (!confirmation) return;
      const { row, action } = confirmation;
      await apiClient.post(`${endpoint}templates/${row.id}/${action}/`, action === "duplicate" ? { name: String(form.get("name")).trim() } : {});
      return action;
    },
    onSuccess: async (action) => {
      setConfirmation(undefined);
      setPage(1);
      setMessage(action === "duplicate" ? "Template duplicated." : "Template archived.");
      await cache.invalidateQueries({ queryKey: ["offboarding"] });
    },
  });

  function confirm(row: TemplateRow, action: "duplicate" | "archive") {
    save.reset();
    setMessage("");
    setConfirmation({ row, action });
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    save.mutate(new FormData(event.currentTarget));
  }

  const data = templates.data;
  const first = data?.results.length ? (data.next ? (page - 1) * data.results.length : data.count - data.results.length) + 1 : 0;
  const last = first && data ? first + data.results.length - 1 : 0;

  return (
    <Card className="min-w-0 space-y-4 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-semibold">Offboarding templates</h2>
        <Button onClick={onCreate}>New template</Button>
      </div>
      <div className="flex flex-wrap gap-2">
        <Input className="w-full sm:max-w-xs" type="search" aria-label="Search templates" placeholder="Search templates…"
          maxLength={150} value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
        <Select className="w-auto max-w-full" aria-label="Filter templates by status" value={status}
          onChange={(event) => { setStatus(event.target.value); setPage(1); }}>
          <option value="">All statuses</option><option value="active">Active</option><option value="archived">Archived</option>
        </Select>
      </div>
      {message && <p role="status" className="text-sm text-green-800">{message}</p>}
      {templates.isPending && <p role="status">Loading templates…</p>}
      {templates.isError && <p role="alert">Couldn’t load templates. <Button size="sm" onClick={() => void templates.refetch()}>Retry</Button></p>}
      {data && <>
        <div className="relative overflow-x-auto rounded-card border border-line" tabIndex={0} role="region" aria-label="Offboarding templates">
          <table className="w-full min-w-[660px] text-left text-sm">
            <thead className="bg-gray-100 text-xs"><tr>{["Template name", "Tasks", "Assigned", "Last updated", "Status", "Actions"].map((label) =>
              <th key={label} scope="col" className="px-3 py-2.5">{label}</th>,
            )}</tr></thead>
            <tbody className="divide-y divide-line">
              {data.results.length === 0 && <tr><td colSpan={6} className="p-5 text-center text-muted">{query || status ? "No templates match these filters." : "No offboarding templates yet."}</td></tr>}
              {data.results.map((row) => {
                const menu = `offboarding-template-actions-${row.id}`;
                const href = templatePath + row.id;
                return <tr key={row.id}>
                  <td className="px-3 py-2.5"><Link href={href} className="font-semibold hover:underline">{row.name}</Link></td>
                  <td className="px-3 py-2.5">{row.task_count}</td>
                  <td className="px-3 py-2.5">{row.assigned}</td>
                  <td className="whitespace-nowrap px-3 py-2.5">{formatDateTime(row.updated_at)}</td>
                  <td className="px-3 py-2.5"><StatusBadge status={row.is_active ? "active" : "archived"} className={row.is_active ? "rounded-full bg-green-800 text-white" : "rounded-full"} /></td>
                  <td className="px-3 py-2.5">
                    <Button size="sm" variant="secondary" aria-label={`Actions for ${row.name}`} popoverTarget={menu}
                      onClick={(event) => {
                        const popover = document.getElementById(menu);
                        const bounds = event.currentTarget.getBoundingClientRect();
                        if (popover) {
                          popover.style.left = `${Math.max(8, bounds.right - 160)}px`;
                          popover.style.top = `${bounds.bottom + 190 <= innerHeight ? bounds.bottom + 4 : Math.max(8, bounds.top - 185)}px`;
                        }
                      }}><MoreHorizontal size={16} /></Button>
                    <div id={menu} popover="auto" aria-label={`Actions for ${row.name}`}
                      className="fixed inset-auto m-0 w-40 rounded-control border border-line bg-surface p-1 shadow-lg open:grid">
                      <Button variant="ghost" size="sm" className="justify-start" popoverTarget={menu} popoverTargetAction="hide"
                        onClick={() => router.push(href)}>View</Button>
                      {row.is_active && <Button variant="ghost" size="sm" className="justify-start" popoverTarget={menu} popoverTargetAction="hide"
                        onClick={() => router.push(href + "?edit=1")}>Edit</Button>}
                      <Button variant="ghost" size="sm" className="justify-start" onClick={() => confirm(row, "duplicate")} popoverTarget={menu} popoverTargetAction="hide">Duplicate</Button>
                      {row.is_active && <>
                        <Button variant="ghost" size="sm" className="justify-start" onClick={() => onAssign(row.id)} popoverTarget={menu} popoverTargetAction="hide">Assign</Button>
                        <Button variant="ghost" size="sm" className="justify-start text-red-700" onClick={() => confirm(row, "archive")} popoverTarget={menu} popoverTargetAction="hide">Archive</Button>
                      </>}
                    </div>
                  </td>
                </tr>;
              })}
            </tbody>
          </table>
        </div>
        <Pagination page={page} count={data.count} hasNext={!!data.next} hasPrevious={!!data.previous} noun="templates"
          summary={<span>Showing {first ? `${first} to ${last}` : "0"} of {data.count} {data.count === 1 ? "template" : "templates"}</span>}
          onPageChange={setPage} />
      </>}
      {confirmation && <Modal title={confirmation.action === "archive" ? "Archive template" : "Duplicate template"}
        onClose={() => { if (!save.isPending) setConfirmation(undefined); }}>
        <form className="space-y-4" onSubmit={submit}>
          {confirmation.action === "archive" ? <p className="text-sm">Archive <strong>{confirmation.row.name}</strong>? Existing assignments will remain available.</p> : (
            <label className="block text-sm">New template name
              <Input name="name" required maxLength={150} defaultValue={confirmation.row.name.slice(0, 143) + " (copy)"} />
            </label>
          )}
          {save.isError && <p role="alert" className="text-sm text-red-700">{firstError(save.error)}</p>}
          <Button type="submit" variant={confirmation.action === "archive" ? "danger" : "primary"} disabled={save.isPending}>
            {confirmation.action === "archive" ? "Archive" : "Duplicate"}
          </Button>
        </form>
      </Modal>}
    </Card>
  );
}
