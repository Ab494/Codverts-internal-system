"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { buttonClass } from "@/components/ui/button";
import { fetchClient } from "@/lib/clients-api";

export default function ClientDetailPage() {
  const params = useParams();
  const id = Number(params.id);

  const { data: client, isLoading, isError } = useQuery({
    queryKey: ["client", id],
    queryFn: () => fetchClient(id),
    enabled: !Number.isNaN(id),
  });

  if (isLoading) return <div className="p-8 text-sm text-gray-500">Loading...</div>;
  if (isError || !client)
    return <div className="p-8 text-sm text-red-600">Client not found.</div>;

  return (
    <div className="p-8">
      <div className="mb-1 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold text-gray-900">{client.name}</h1>
        <Link href={`/dashboard/clients/${client.id}/edit`} className={buttonClass("secondary")}>
          Edit
        </Link>
      </div>
      <p className="mb-6 text-sm text-gray-500">{client.industry || "No industry set"}</p>

      <div className="grid max-w-2xl grid-cols-2 gap-4 rounded-lg border border-gray-200 bg-white p-6 text-sm">
        <div>
          <p className="text-gray-500">Status</p>
          <p className="font-medium text-gray-900">{client.status}</p>
        </div>
        <div>
          <p className="text-gray-500">Account Manager</p>
          <p className="font-medium text-gray-900">
            {client.account_manager_name || "Unassigned"}
          </p>
        </div>
        <div>
          <p className="text-gray-500">Email</p>
          <p className="font-medium text-gray-900">{client.email || "—"}</p>
        </div>
        <div>
          <p className="text-gray-500">Phone</p>
          <p className="font-medium text-gray-900">{client.phone || "—"}</p>
        </div>
        <div>
          <p className="text-gray-500">Website</p>
          <p className="font-medium text-gray-900">{client.website || "—"}</p>
        </div>
        <div>
          <p className="text-gray-500">Created</p>
          <p className="font-medium text-gray-900">
            {new Date(client.created_at).toLocaleDateString()}
          </p>
        </div>
      </div>

      <h2 className="mb-3 mt-8 text-sm font-semibold text-gray-900">Contacts</h2>
      {client.contacts.length === 0 ? (
        <p className="text-sm text-gray-400">No contacts yet.</p>
      ) : (
        <div className="max-w-2xl space-y-2">
          {client.contacts.map((contact) => (
            <div
              key={contact.id}
              className="rounded-md border border-gray-200 bg-white p-3 text-sm"
            >
              <p className="font-medium text-gray-900">
                {contact.first_name} {contact.last_name}
                {contact.is_primary && (
                  <span className="ml-2 rounded-full bg-gray-100 px-2 py-0.5 text-xs text-gray-600">
                    Primary
                  </span>
                )}
              </p>
              <p className="text-gray-500">{contact.job_title}</p>
              <p className="text-gray-500">{contact.email}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}