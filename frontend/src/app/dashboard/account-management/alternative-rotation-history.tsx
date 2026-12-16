"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Select } from "@/components/ui/field";
import { Pagination } from "@/components/ui/pagination";
import {
  fetchAlternativeRotations,
  fetchAlternativeBulkRotations,
  type AlternativeRotationState,
} from "@/lib/account-management-api";
import { formatDateTime } from "@/lib/format";

const labels: Record<AlternativeRotationState, string> = {
  queued: "Queued",
  checking: "Checking result",
  password_changed: "Password changed",
  failed: "Failed",
  unavailable: "Unavailable",
  needs_review: "Needs review",
};

export function AlternativeRotationHistory({
  operatorId,
  onOpen,
}: {
  operatorId: number;
  onOpen: (id: string, bulk: boolean) => void;
}) {
  const [mode, setMode] = useState<"individual" | "bulk">("individual");
  const [page, setPage] = useState(1);
  const bulk = mode === "bulk";

  const history = useQuery({
    queryKey: [
      "account-management",
      "alternative-history",
      operatorId,
      mode,
      page,
    ],
    queryFn: async ({ signal }) => {
      if (bulk) {
        const result = await fetchAlternativeBulkRotations(page, signal);

        return {
          ...result,
          results: result.results.map((row) => ({
            ...row,
            account: "Multiple systems",
            system: "Bulk rotation",
            outcome: "View results",
          })),
        };
      }

      const result = await fetchAlternativeRotations(page, signal);

      return {
        ...result,
        results: result.results.map((row) => ({
          ...row,
          account: row.email,
          system: `Deployment #${row.deployment}`,
          outcome: labels[row.state],
        })),
      };
    },
    staleTime: 0,
    refetchInterval: 15000,
    refetchOnWindowFocus: true,
  });

  return (
    <Card className="min-w-0 space-y-4 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-semibold">
            Alternative administrator history
          </h2>
          <p className="text-xs text-muted">
            Track your individual and bulk password changes.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Select
            aria-label="Rotation request type"
            value={mode}
            onChange={(event) => {
              setMode(event.target.value as "individual" | "bulk");
              setPage(1);
            }}
          >
            <option value="individual">Individual changes</option>
            <option value="bulk">Bulk changes</option>
          </Select>

          <Button
            size="sm"
            variant="secondary"
            disabled={history.isFetching}
            onClick={() => void history.refetch()}
          >
            Refresh
          </Button>
        </div>
      </div>

      {history.isPending && (
        <p role="status" className="text-sm text-muted">
          Loading password change history…
        </p>
      )}

      {history.isError && (
        <p role="alert" className="text-sm text-red-700">
          Could not load password change history.
          <Button size="sm" variant="secondary"
            onClick={() => void history.refetch()}>
            Retry
          </Button>
        </p>
      )}

      {!history.isError && history.data && (
        <>
          <div className="overflow-x-auto rounded-card border border-line"
            role="region" aria-label="Alternative administrator history"
            tabIndex={0}>
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="bg-gray-50 text-xs text-muted">
                <tr>
                  {["System", "Account", "Reason", "Created", "Outcome", "Action"]
                    .map((label) => (
                      <th key={label} scope="col"
                        className="border-r border-line p-3 last:border-r-0">
                        {label}
                      </th>
                    ))}
                </tr>
              </thead>

              <tbody className="divide-y divide-line">
                {history.data.results.map((row) => (
                  <tr key={row.id} className="hover:bg-gray-50">
                    <td className="border-r border-line p-3 font-medium">
                      {row.system}
                    </td>
                    <td className="max-w-56 break-all border-r border-line p-3">
                      {row.account}
                    </td>
                    <td className="max-w-64 break-words border-r border-line p-3">
                      {row.reason}
                    </td>
                    <td className="whitespace-nowrap border-r border-line p-3">
                      {formatDateTime(row.created_at)}
                    </td>
                    <td className="border-r border-line p-3">
                      {row.outcome}
                    </td>
                    <td className="p-3">
                      <Button size="sm" variant="secondary"
                        onClick={() => onOpen(row.id, bulk)}>
                        View results
                      </Button>
                    </td>
                  </tr>
                ))}

                {!history.data.results.length && (
                  <tr>
                    <td colSpan={6}
                      className="p-6 text-center text-muted">
                      No password change requests recorded.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          <Pagination
            page={page}
            count={history.data.count}
            hasPrevious={!!history.data.previous}
            hasNext={!!history.data.next}
            noun="requests"
            onPageChange={setPage}
          />
        </>
      )}
    </Card>
  );
}
