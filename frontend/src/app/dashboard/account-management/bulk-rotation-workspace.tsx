"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { RefreshCw, Layers, ArrowRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Pagination } from "@/components/ui/pagination";
import { fetchBulkRotations } from "@/lib/account-management-api";
import { formatDateTime } from "@/lib/format";

export function BulkRotationWorkspace({
  operatorId,
  onOpen,
  onCreate,
}: {
  operatorId: number;
  onOpen: (id: string) => void;
  onCreate: () => void;
}) {
  const [page, setPage] = useState(1);

  const requests = useQuery({
    queryKey: ["account-management", "bulk-requests", operatorId, page],
    queryFn: ({ signal }) => fetchBulkRotations(page, signal),
    staleTime: 0,
  });

  return (
    <div className="space-y-4">
      <Card className="p-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="rounded-lg bg-brand-50 p-3 text-brand-600">
              <Layers size={22} aria-hidden="true" />
            </div>
            <div>
              <h2 className="font-semibold">Bulk password changes</h2>
              <p className="text-xs text-muted">
                Manage and track password changes across multiple systems.
              </p>
            </div>
          </div>

          <Button onClick={onCreate}>
            New bulk rotation
            <ArrowRight size={16} aria-hidden="true" />
          </Button>
        </div>
      </Card>

      <Card className="space-y-4 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold">Rotation requests</h2>
            <p className="text-xs text-muted">
              {requests.data
                ? `${requests.data.count} recorded requests`
                : "Track your password change requests"}
            </p>
          </div>

          <Button
            size="sm"
            variant="secondary"
            disabled={requests.isFetching}
            onClick={() => void requests.refetch()}
          >
            <RefreshCw
              size={14}
              className={requests.isFetching ? "animate-spin" : ""}
              aria-hidden="true"
            />
            Refresh
          </Button>
        </div>

        {requests.isPending && (
          <p role="status" className="py-8 text-center text-sm text-muted">
            Loading rotation requests…
          </p>
        )}

        {requests.isError && (
          <p role="alert" className="text-sm text-red-700">
            Could not load rotation requests. Please refresh.
          </p>
        )}

        {requests.data && !requests.data.results.length && (
          <EmptyState
            title="No bulk rotation requests"
            description="Select ready systems to start a bulk password change."
            action={
              <Button size="sm" onClick={onCreate}>
                Select systems
              </Button>
            }
          />
        )}

        {!!requests.data?.results.length && (
          <>
            <div className="overflow-x-auto rounded-card border border-line">
              <table className="w-full text-left text-sm">
                <thead className="bg-gray-50 text-xs text-muted">
                  <tr>
                    <th scope="col" className="px-4 py-3">Request</th>
                    <th scope="col" className="px-4 py-3">Created</th>
                    <th scope="col" className="px-4 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {requests.data.results.map((request) => (
                    <tr key={request.id} className="hover:bg-gray-50">
                      <td className="px-4 py-3 font-medium">
                        {request.reason}
                      </td>
                      <td className="px-4 py-3 text-muted">
                        {formatDateTime(request.created_at)}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => onOpen(request.id)}
                        >
                          View results
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <Pagination
              page={page}
              count={requests.data.count}
              hasNext={!!requests.data.next}
              hasPrevious={!!requests.data.previous}
              noun="requests"
              onPageChange={setPage}
            />
          </>
        )}
      </Card>
    </div>
  );
}
