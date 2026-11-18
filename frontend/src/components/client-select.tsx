"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { fetchClients } from "@/lib/clients-api";

export function ClientSelect({
  value,
  onChange,
}: {
  value: string;
  onChange: (value: string) => void;
}) {
  const { data, isLoading } = useQuery({
    queryKey: ["clients", ""],
    queryFn: () => fetchClients({ page_size: 100, ordering: "name" }),
  });

  if (isLoading) return <p className="text-sm text-gray-500">Loading clients...</p>;

  if (!data || data.results.length === 0) {
    return (
      <p className="text-sm text-gray-600">
        No clients yet.{" "}
        <Link href="/dashboard/clients/new" className="text-blue-600 hover:underline">
          Create a client first
        </Link>
        .
      </p>
    );
  }

  return (
    <select
      required
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none"
    >
      <option value="">Select a client</option>
      {data.results.map((client) => (
        <option key={client.id} value={client.id}>
          {client.name}
        </option>
      ))}
    </select>
  );
}