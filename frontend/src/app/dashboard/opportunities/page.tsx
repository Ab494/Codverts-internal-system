"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { fetchOpportunities } from "@/lib/sales-api";

const STAGE_STYLES: Record<string, string> = {
  qualification: "bg-gray-100 text-gray-700",
  proposal: "bg-blue-100 text-blue-700",
  negotiation: "bg-yellow-100 text-yellow-700",
  won: "bg-green-100 text-green-700",
  lost: "bg-red-100 text-red-700",
};

export default function OpportunitiesPage() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["opportunities"],
    queryFn: fetchOpportunities,
  });

  return (
    <div className="p-8">
      <h1 className="mb-6 text-xl font-semibold text-gray-900">Opportunities</h1>

      {isLoading && <p className="text-sm text-gray-500">Loading...</p>}
      {isError && <p className="text-sm text-red-600">Failed to load opportunities.</p>}

      {data && (
        <div className="overflow-hidden rounded-lg border border-gray-200 bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-gray-200 bg-gray-50 text-gray-500">
              <tr>
                <th className="px-4 py-3 font-medium">Name</th>
                <th className="px-4 py-3 font-medium">Client</th>
                <th className="px-4 py-3 font-medium">Stage</th>
                <th className="px-4 py-3 font-medium">Estimated Value</th>
                <th className="px-4 py-3 font-medium">Salesperson</th>
              </tr>
            </thead>
            <tbody>
              {data.results.map((opp) => (
                <tr
                  key={opp.id}
                  className="border-b border-gray-100 last:border-0 hover:bg-gray-50"
                >
                  <td className="px-4 py-3">
                    <Link
                      href={`/dashboard/opportunities/${opp.id}`}
                      className="font-medium text-gray-900 hover:underline"
                    >
                      {opp.name}
                    </Link>
                  </td>
                  <td className="px-4 py-3 text-gray-600">{opp.client_name}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`rounded-full px-2 py-1 text-xs font-medium ${STAGE_STYLES[opp.stage]}`}
                    >
                      {opp.stage}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-gray-600">
                    {opp.estimated_value
                      ? `KES ${Number(opp.estimated_value).toLocaleString()}`
                      : "—"}
                  </td>
                  <td className="px-4 py-3 text-gray-600">
                    {opp.salesperson_name || "Unassigned"}
                  </td>
                </tr>
              ))}
              {data.results.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-gray-400">
                    No opportunities found.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
