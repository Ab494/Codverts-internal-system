"use client";

import { useState } from "react";
import { ChevronLeft, ChevronRight, Copy, Eye, Layers, MoreHorizontal, Pencil, Search, UserPlus } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/field";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatDate } from "@/lib/format";

import { TemplateCategory } from "./template-category";
import type { Template } from "./template-detail";

const pageSize = 10;

export function TemplatesTable({ templates, loading, failed, onRetry, onView, onAssign, onAssignments }: {
  templates: Template[];
  loading: boolean;
  failed: boolean;
  onRetry: () => void;
  onView: (id: number, editor?: "edit" | "duplicate") => void;
  onAssign: (id: number) => void;
  onAssignments: (id: number) => void;
}) {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [page, setPage] = useState(1);
  const categories = [...new Set(templates.map((template) => template.category))].sort();
  const term = search.trim().toLowerCase();
  const filtered = templates.filter((template) =>
    (!category || template.category === category) &&
    [template.name, template.description, template.department_name].some((field) => field.toLowerCase().includes(term)),
  );
  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
  const currentPage = Math.min(page, pageCount);
  const offset = (currentPage - 1) * pageSize;
  const rows = filtered.slice(offset, offset + pageSize);

  return (
    <Card className="min-w-0 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-semibold">Onboarding Templates</h2>
          <p className="text-sm text-muted">Reusable checklists for different roles and departments.</p>
        </div>
        <div className="flex w-full flex-wrap gap-2 sm:w-auto">
          <div className="relative min-w-0 flex-1 sm:w-56">
            <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
            <Input type="search" aria-label="Search templates" placeholder="Search templates…" className="pl-9"
              value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
          </div>
          <Select aria-label="Filter by category" className="w-auto max-w-full" value={category}
            onChange={(event) => { setCategory(event.target.value); setPage(1); }}>
            <option value="">All categories</option>
            {categories.map((value) => <option key={value} value={value}>{value}</option>)}
          </Select>
        </div>
      </div>
      {loading && <p role="status">Loading templates…</p>}
      {failed && <p role="alert">Couldn’t load templates. <Button onClick={onRetry}>Retry</Button></p>}
      {!loading && !failed && (
        <>
          <div className="relative overflow-x-auto rounded-card border border-line" tabIndex={0} role="region" aria-label="Onboarding templates table">
            <table className="w-full min-w-[740px] text-left text-sm">
              <thead className="bg-gray-100/80 text-xs">
                <tr>
                  {["Template name", "Category", "Tasks", "Assigned", "Status", "Updated", "Actions"].map((column) => (
                    <th key={column} scope="col" className={`px-3 py-3 ${column === "Tasks" || column === "Assigned" ? "text-center" : ""}`}>{column}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rows.length === 0 && <tr><td colSpan={7} className="p-5 text-center text-muted">{templates.length ? "No templates match your filters." : "Create a template to start onboarding new hires."}</td></tr>}
                {rows.map((template) => (
                  <tr key={template.id}>
                    <td className="px-3 py-2"><button type="button" className="flex items-center gap-3 text-left font-semibold hover:underline" onClick={() => onView(template.id)}>
                      <Layers size={17} className="shrink-0 text-indigo-800" /> {template.name}
                    </button></td>
                    <td className="px-3 py-2"><TemplateCategory category={template.category} /></td>
                    <td className="px-3 py-2 text-center">{template.items.length}</td>
                    <td className="px-3 py-2 text-center">{template.assigned}</td>
                    <td className="px-3 py-2"><StatusBadge status={template.is_active ? "active" : "inactive"} className={template.is_active ? "rounded-full bg-green-800 text-white" : "rounded-full"} /></td>
                    <td className="whitespace-nowrap px-3 py-2">{formatDate(template.updated_at)}</td>
                    <td className="px-2 py-2">
                      <div className="flex items-center">
                        <Button size="sm" variant="ghost" className="p-2" title="View template" aria-label={`View ${template.name}`} onClick={() => onView(template.id)}><Eye size={16} /></Button>
                        <Button size="sm" variant="ghost" className="p-2" title="Edit template" aria-label={`Edit ${template.name}`} onClick={() => onView(template.id, "edit")}><Pencil size={16} /></Button>
                        <Button size="sm" variant="ghost" className="p-2" title="Duplicate template" aria-label={`Duplicate ${template.name}`} onClick={() => onView(template.id, "duplicate")}><Copy size={16} /></Button>
                        <Button size="sm" variant="ghost" className="p-2" title="Assign template" aria-label={`Assign ${template.name}`} onClick={() => onAssign(template.id)}><UserPlus size={16} /></Button>
                        <Button size="sm" variant="ghost" className="p-2" title="View assignments" aria-label={`View assignments for ${template.name}`} onClick={() => onAssignments(template.id)}><MoreHorizontal size={16} /></Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-muted">
            <p>Showing {rows.length ? `${offset + 1}–${offset + rows.length}` : "0"} of {filtered.length} templates</p>
            <div className="flex items-center gap-1">
              <Button size="sm" variant="secondary" aria-label="Previous page" disabled={currentPage === 1} onClick={() => setPage(currentPage - 1)}><ChevronLeft size={16} /></Button>
              <span aria-current="page" className="rounded-control bg-ink px-3 py-1.5 text-white">{currentPage}</span>
              <Button size="sm" variant="secondary" aria-label="Next page" disabled={currentPage === pageCount} onClick={() => setPage(currentPage + 1)}><ChevronRight size={16} /></Button>
            </div>
          </div>
        </>
      )}
    </Card>
  );
}
