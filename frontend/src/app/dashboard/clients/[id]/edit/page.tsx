"use client";

import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ClientForm } from "@/components/client-form";
import { fetchClient } from "@/lib/clients-api";

export default function EditClientPage() {
  const params = useParams();
  const id = Number(params.id);

  const { data: client, isLoading, isError } = useQuery({
    queryKey: ["client", id],
    queryFn: () => fetchClient(id),
    enabled: !Number.isNaN(id),
  });

  if (isLoading) return <div className="p-8 text-sm text-gray-500">Loading...</div>;
  if (isError || !client) return <div className="p-8 text-sm text-red-600">Client not found.</div>;

  return <ClientForm client={client} />;
}
