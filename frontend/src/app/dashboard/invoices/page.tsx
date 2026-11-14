"use client";

import { StatusBadge } from "@/components/ui/status-badge";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { buttonClass } from "@/components/ui/button";
import { fetchInvoices } from "@/lib/finance-api";

export default function InvoicesPage() {
  const [search, setSearch] = useState("");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["invoices", search],
    queryFn: () => fetchInvoices(search || undefined),
  });

  return (
    <div className="p-8">
      <div className="mb-6 flex items-center justify-between gap-3">
        <h1 className="text-xl font-semibold text-gray-900">Invoices</h1>
        <Link href="/dashboard/invoices/new" className={buttonClass("primary")}>
          New invoice
        </Link>
      </div>

      <input
        type="text"
        placeholder="Search invoices..."
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        className="mb-4 w-full max-w-sm rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none"
      />

      {isLoading && <p className="text-sm text-gray-500">Loading...</p>}
      {isError && <p className="text-sm text-red-600">Failed to load invoices.</p>}

      {data && (
        <div className="overflow-hidden rounded-lg border border-gray-200 bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-gray-200 bg-gray-50 text-gray-500">
              <tr>
                <th className="px-4 py-3 font-medium">Reference</th>
                <th className="px-4 py-3 font-medium">Client</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Due</th>
                <th className="px-4 py-3 font-medium">Total</th>
                <th className="px-4 py-3 font-medium">Balance</th>
              </tr>
            </thead>
            <tbody>
              {data.results.map((inv) => (
                <tr
                  key={inv.id}
                  className="border-b border-gray-100 last:border-0 hover:bg-gray-50"
                >
                  <td className="px-4 py-3">
                    <Link
                      href={`/dashboard/invoices/${inv.id}`}
                      className="font-medium text-gray-900 hover:underline"
                    >
                      {inv.reference}
                    </Link>
                  </td>
                  <td className="px-4 py-3 text-gray-600">{inv.client_name}</td>
                  <td className="px-4 py-3">
                    <StatusBadge status={inv.status} />
                  </td>
                  <td className="px-4 py-3 text-gray-600">{inv.due_date}</td>
                  <td className="px-4 py-3 text-gray-600">
                    KES {Number(inv.total).toLocaleString()}
                  </td>
                  <td className="px-4 py-3 text-gray-600">
                    KES {Number(inv.balance_due).toLocaleString()}
                  </td>
                </tr>
              ))}
              {data.results.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-gray-400">
                    No invoices found.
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
