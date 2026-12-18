"use client";

import { Can } from "@/components/can";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import {
  DEFAULT_PHASES,
  createPhase,
  deletePhase,
  fetchProjectPhases,
  type Phase,
} from "@/lib/phases-api";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { PhaseModal } from "@/components/phase-modal";

const TH = "whitespace-nowrap px-4 py-3 font-medium";
const TD = "px-4 py-2.5";

export function PhasesPanel({ projectId }: { projectId: number }) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState<Phase | "new" | null>(null);
  const [actionError, setActionError] = useState("");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["project-phases", projectId],
    queryFn: () => fetchProjectPhases(projectId),
  });

  function refresh() {
    queryClient.invalidateQueries({ queryKey: ["project-phases", projectId] });
    queryClient.invalidateQueries({ queryKey: ["phases", projectId] });
  }

  const useTemplate = useMutation({
    mutationFn: async () => {
      for (let i = 0; i < DEFAULT_PHASES.length; i++) {
        await createPhase({
          project: projectId,
          name: DEFAULT_PHASES[i],
          order: i + 1,
          status: "planned",
          start_date: null,
          end_date: null,
          payment_percent: null,
        });
      }
    },
    onSuccess: () => {
      setActionError("");
      refresh();
    },
    onError: (err) => {
      setActionError(firstError(err));
      refresh();
    },
  });

  const remove = useMutation({
    mutationFn: (id: number) => deletePhase(id),
    onSuccess: () => {
      setActionError("");
      refresh();
    },
    onError: (err) => setActionError(firstError(err)),
  });

  const phases = data ?? [];
  const allocated = phases.reduce((sum, p) => sum + (p.payment_percent ? Number(p.payment_percent) : 0), 0);
  const nextOrder = phases.length ? Math.max(...phases.map((p) => p.order)) + 1 : 1;

  return (
    <section className="rounded-card border border-line bg-surface shadow-card">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
        <div>
          <h2 className="text-base font-semibold text-ink">Phases</h2>
          <p className="text-[0.85rem] text-muted">The stages of this system, and the payment due as each one completes.</p>
        </div>
        <div className="flex items-center gap-2">
          {phases.length === 0 && !isLoading && (
            <Button variant="secondary" disabled={useTemplate.isPending} onClick={() => useTemplate.mutate()}>
              {useTemplate.isPending ? "Adding…" : "Use default phases"}
            </Button>
          )}
          <Can code="systems.add_phases">
            <Button onClick={() => setForm("new")}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Add phase
            </Button>
          </Can>
        </div>
      </header>

      {phases.length > 0 && (
        <div className="border-b border-line px-4 py-3">
          <div className="flex items-center justify-between text-[0.85rem]">
            <span className="text-muted">Payment milestones</span>
            <span className={allocated > 100 ? "font-medium text-danger" : "text-ink"}>
              {allocated}% allocated
              {allocated < 100 && <span className="text-muted"> · {Math.round((100 - allocated) * 100) / 100}% unassigned</span>}
            </span>
          </div>
          <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-gray-200">
            <div
              className={allocated > 100 ? "h-full bg-danger" : "h-full bg-success"}
              style={{ width: `${Math.min(allocated, 100)}%` }}
            />
          </div>
        </div>
      )}

      {actionError && <p className="px-4 pt-3 text-[0.85rem] text-red-600">{actionError}</p>}

      {isError ? (
        <p className="p-4 text-[0.9rem] text-red-600">Failed to load phases.</p>
      ) : isLoading ? (
        <div className="p-4">
          <Skeleton className="h-24 w-full" />
        </div>
      ) : phases.length === 0 ? (
        <div className="p-4">
          <EmptyState
            title="No phases yet"
            description="Start from the default phases, or add your own. Tasks can then be grouped by phase."
          />
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[0.9rem]">
            <thead className="border-b border-line bg-gray-50 text-gray-600">
              <tr>
                <th className={TH}>#</th>
                <th className={TH}>Phase</th>
                <th className={TH}>Dates</th>
                <th className={TH}>Status</th>
                <th className={TH}>Payment</th>
                <th className={TH}>Tasks</th>
                <th className={`${TH} text-right`}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {phases.map((p) => (
                <tr key={p.id} className="border-b border-line last:border-0 even:bg-gray-50/60">
                  <td className={`${TD} text-muted`}>{p.order}</td>
                  <td className={`${TD} font-medium text-ink`}>{p.name}</td>
                  <td className={`${TD} whitespace-nowrap text-gray-600`}>
                    {p.start_date || p.end_date ? `${formatDate(p.start_date)} → ${formatDate(p.end_date)}` : "-"}
                  </td>
                  <td className={TD}>
                    <StatusBadge status={p.status} className="text-xs" />
                  </td>
                  <td className={`${TD} text-gray-600`}>{p.payment_percent ? `${Number(p.payment_percent)}%` : "-"}</td>
                  <td className={`${TD} text-gray-600`}>
                    {p.task_total === null ? "-" : `${p.task_done} / ${p.task_total}`}
                  </td>
                  <td className={TD}>
                    <div className="flex justify-end gap-1.5">
                      <Can code="systems.edit_phases">
                        <Button variant="info" size="sm" onClick={() => setForm(p)}>
                          Edit
                        </Button>
                      </Can>
                      <Can code="systems.delete_phases">
                        <Button
                          variant="danger"
                          size="sm"
                          disabled={remove.isPending}
                          onClick={() => {
                            if (window.confirm(`Delete the phase "${p.name}"?`)) remove.mutate(p.id);
                          }}
                        >
                          Delete
                        </Button>
                      </Can>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {form && (
        <PhaseModal
          projectId={projectId}
          item={form === "new" ? null : form}
          nextOrder={nextOrder}
          onClose={() => setForm(null)}
        />
      )}
    </section>
  );
}
