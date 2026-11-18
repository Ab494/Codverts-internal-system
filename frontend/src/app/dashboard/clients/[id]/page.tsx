"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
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

  if (isLoading) {
    return <div className="p-8 text-sm text-gray-500">Loading...</div>;
  }

  if (isError || !client) {
    return <div className="p-8 text-sm text-red-600">Client not found.</div>;
  }

  return (
    <div className="p-8">
      <div className="mb-7 flex flex-wrap items-center justify-between gap-4">
        <div className="flex min-w-0 items-center gap-4">
          <Link
            href="/dashboard/clients"
            className="inline-flex shrink-0 items-center gap-2 rounded-control border border-line bg-surface px-3.5 py-2 text-[14px] font-medium text-gray-700 shadow-sm transition-colors hover:border-gray-300 hover:bg-gray-50 hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-2"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Back to Clients
          </Link>

          <div className="min-w-0">
            <h1 className="truncate text-[26px] font-semibold leading-tight text-ink">
              {client.name}
            </h1>
            <p className="mt-1 text-sm text-gray-500">
              {client.industry || "No industry set"}
            </p>
          </div>
        </div>

        <Link
          href={`/dashboard/clients/${client.id}/edit`}
          className={buttonClass("secondary")}
        >
          Edit
        </Link>
      </div>

      <section className="max-w-5xl rounded-xl border border-gray-200 bg-white p-6">
        <h2 className="mb-5 text-[17px] font-semibold text-gray-900">
          Client information
        </h2>

        <div className="grid gap-x-12 gap-y-6 sm:grid-cols-2">
          <div>
            <p className="mb-1 text-sm text-gray-500">Status</p>
            <p className="font-medium text-gray-900">{client.status}</p>
          </div>

          <div>
            <p className="mb-1 text-sm text-gray-500">Account Manager</p>
            <p className="font-medium text-gray-900">
              {client.account_manager_name || "Unassigned"}
            </p>
          </div>

          <div>
            <p className="mb-1 text-sm text-gray-500">Email</p>
            <p className="break-all font-medium text-gray-900">
              {client.email || "—"}
            </p>
          </div>

          <div>
            <p className="mb-1 text-sm text-gray-500">Phone</p>
            <p className="font-medium text-gray-900">{client.phone || "—"}</p>
          </div>

          <div>
            <p className="mb-1 text-sm text-gray-500">Website</p>
            <p className="break-all font-medium text-gray-900">
              {client.website || "—"}
            </p>
          </div>

          <div>
            <p className="mb-1 text-sm text-gray-500">Created</p>
            <p className="font-medium text-gray-900">
              {new Date(client.created_at).toLocaleDateString()}
            </p>
          </div>
        </div>
      </section>

      <section className="mt-8 max-w-5xl">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-[17px] font-semibold text-gray-900">
            Contacts
          </h2>
          <span className="text-sm text-gray-500">
            {client.contacts.length}{" "}
            {client.contacts.length === 1 ? "contact" : "contacts"}
          </span>
        </div>

        {client.contacts.length === 0 ? (
          <div className="rounded-xl border border-gray-200 bg-white p-6 text-sm text-gray-400">
            No contacts yet.
          </div>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            {client.contacts.map((contact) => (
              <div
                key={contact.id}
                className="rounded-xl border border-gray-200 bg-white p-5"
              >
                <div className="mb-2 flex flex-wrap items-center gap-2">
                  <p className="font-semibold text-gray-900">
                    {contact.first_name} {contact.last_name}
                  </p>

                  {contact.is_primary && (
                    <span className="rounded-full bg-gray-100 px-2.5 py-1 text-xs font-medium text-gray-600">
                      Primary
                    </span>
                  )}
                </div>

                <p className="text-sm text-gray-500">
                  {contact.job_title || "No job title"}
                </p>
                <p className="mt-2 break-all text-sm text-gray-600">
                  {contact.email || "No email provided"}
                </p>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
