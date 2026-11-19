"use client";

import { Can } from "@/components/can";
import Image from "next/image";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  Building2,
  CalendarDays,
  ExternalLink,
  Globe,
  Mail,
  Pencil,
  Phone,
  UserRound,
  Users,
  Activity,
} from "lucide-react";
import { ClientQuotations } from "@/components/client-quotations";
import { fetchClient } from "@/lib/clients-api";

const statusStyles: Record<string, string> = {
  lead: "bg-emerald-100 text-emerald-700",
  active: "bg-emerald-100 text-emerald-700",
  inactive: "bg-gray-100 text-gray-600",
  archived: "bg-slate-100 text-slate-600",
};

function getInitials(firstName: string, lastName: string) {
  return `${firstName.charAt(0)}${lastName.charAt(0)}`.toUpperCase();
}

function DetailItem({
  icon: Icon,
  label,
  children,
}: {
  icon: React.ElementType;
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex min-w-0 items-start gap-4">
      <div className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-cyan-50 text-cyan-600">
        <Icon className="h-5 w-5" />
      </div>
      <div className="min-w-0">
        <p className="mb-1 text-sm font-medium text-slate-500">{label}</p>
        <div className="break-words text-[15px] font-semibold text-slate-900">
          {children}
        </div>
      </div>
    </div>
  );
}

export default function ClientDetailPage() {
  const params = useParams();
  const id = Number(params.id);

  const { data: client, isLoading, isError } = useQuery({
    queryKey: ["client", id],
    queryFn: () => fetchClient(id),
    enabled: !Number.isNaN(id),
  });

  if (isLoading) {
    return <div className="p-8 text-sm text-slate-500">Loading client...</div>;
  }

  if (isError || !client) {
    return <div className="p-8 text-sm text-red-600">Client not found.</div>;
  }

  const website = client.website
    ? client.website.startsWith("http")
      ? client.website
      : `https://${client.website}`
    : null;

  return (
    <div className="min-h-full bg-slate-50/70 p-5 md:p-8">
      {/* Client header */}
      <div className="mb-6 flex flex-wrap items-center justify-between gap-5">
        <div className="flex min-w-0 items-center gap-5">
          <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-500 to-blue-700 text-white shadow-lg shadow-cyan-900/15">
            <Users className="h-8 w-8" />
          </div>

          <div className="min-w-0">
            <h1 className="truncate text-2xl font-bold tracking-tight text-slate-900 md:text-[28px]">
              {client.name}
            </h1>
            <p className="mt-1 text-sm font-medium text-slate-500 md:text-base">
              {client.industry || "No industry specified"}
            </p>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <Link
            href="/dashboard/clients"
            className="inline-flex items-center gap-2 rounded-xl border border-blue-200 bg-white px-4 py-2.5 text-sm font-semibold text-blue-700 shadow-sm transition-all hover:border-blue-300 hover:bg-blue-50"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Clients
          </Link>

          <Can code="clients.edit_client">
            <Link
              href={`/dashboard/clients/${client.id}/edit`}
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-cyan-600 to-blue-700 px-4 py-2.5 text-sm font-semibold text-white shadow-md shadow-blue-900/15 transition-all hover:from-cyan-700 hover:to-blue-800"
            >
              <Pencil className="h-4 w-4" />
              Edit Client
            </Link>
          </Can>
        </div>
      </div>

      {/* Client information */}
      <section className="overflow-hidden rounded-2xl border border-blue-100/80 bg-white shadow-[0_4px_18px_rgba(30,64,175,0.07)]">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-5 md:px-7">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-cyan-50 text-cyan-600">
              <Building2 className="h-5 w-5" />
            </div>
            <h2 className="text-lg font-bold text-slate-900">
              Client Information
            </h2>
          </div>

          <span
            className={`inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-xs font-semibold capitalize ${
              statusStyles[client.status] || "bg-slate-100 text-slate-600"
            }`}
          >
            <span className="h-2 w-2 rounded-full bg-current" />
            {client.status}
          </span>
        </div>

        <div className="grid gap-7 p-5 md:p-7 lg:grid-cols-[1fr_1fr_280px] lg:gap-8">
          {/* First information column */}
          <div className="space-y-7">
            <DetailItem icon={Activity} label="Status">
              <span className="capitalize">{client.status}</span>
            </DetailItem>

            <DetailItem icon={Mail} label="Email">
              {client.email ? (
                <a
                  href={`mailto:${client.email}`}
                  className="transition-colors hover:text-cyan-700"
                >
                  {client.email}
                </a>
              ) : (
                "Not provided"
              )}
            </DetailItem>

            <DetailItem icon={Globe} label="Website">
              {website ? (
                <a
                  href={website}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-2 text-blue-600 underline decoration-blue-200 underline-offset-4 hover:text-blue-800"
                >
                  {client.website}
                  <ExternalLink className="h-4 w-4 shrink-0" />
                </a>
              ) : (
                "Not provided"
              )}
            </DetailItem>
          </div>

          {/* Second information column */}
          <div className="space-y-7 border-t border-slate-100 pt-7 md:border-t-0 md:pt-0 lg:border-l lg:border-slate-200 lg:pl-8">
            <DetailItem icon={UserRound} label="Account Manager">
              {client.account_manager_name || "Unassigned"}
            </DetailItem>

            <DetailItem icon={Phone} label="Phone">
              {client.phone ? (
                <a href={`tel:${client.phone}`} className="hover:text-cyan-700">
                  {client.phone}
                </a>
              ) : (
                "Not provided"
              )}
            </DetailItem>

            <DetailItem icon={CalendarDays} label="Created">
              {new Date(client.created_at).toLocaleDateString(undefined, {
                day: "numeric",
                month: "short",
                year: "numeric",
              })}
            </DetailItem>
          </div>

          {/* Branding panel */}
          <div className="flex min-h-[210px] items-center justify-center rounded-2xl bg-gradient-to-br from-blue-50 to-cyan-50 p-6">
            <div className="relative h-[170px] w-full max-w-[250px]">
              <Image
                src="/logo.jpg"
                alt="Codverts Systems"
                fill
                sizes="250px"
                className="object-contain"
              />
            </div>
          </div>
        </div>
      </section>

      {/* Contacts */}
      <section className="mt-7 overflow-hidden rounded-2xl border border-blue-100/80 bg-white shadow-[0_4px_18px_rgba(30,64,175,0.07)]">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4 md:px-7">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-cyan-50 text-cyan-600">
              <Users className="h-5 w-5" />
            </div>
            <h2 className="text-lg font-bold text-slate-900">Contacts</h2>
          </div>

          <span className="rounded-full bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-700">
            {client.contacts.length}{" "}
            {client.contacts.length === 1 ? "contact" : "contacts"}
          </span>
        </div>

        {client.contacts.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No contacts have been added for this client yet.
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {client.contacts.map((contact) => {
              const fullName =
                `${contact.first_name} ${contact.last_name}`.trim();

              return (
                <div
                  key={contact.id}
                  className="flex flex-wrap items-center justify-between gap-5 px-5 py-5 transition-colors hover:bg-slate-50/70 md:px-7"
                >
                  <div className="flex min-w-0 items-center gap-4">
                    <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-cyan-500 to-blue-700 text-lg font-bold text-white shadow-md shadow-blue-900/15">
                      {getInitials(contact.first_name, contact.last_name)}
                    </div>

                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="font-bold text-slate-900">
                          {fullName}
                        </h3>

                        {contact.is_primary && (
                          <span className="rounded-full bg-blue-50 px-2.5 py-1 text-xs font-semibold text-blue-700">
                            Primary
                          </span>
                        )}
                      </div>

                      <p className="mt-1 text-sm text-slate-500">
                        {contact.job_title || "No job title specified"}
                      </p>

                      {contact.email && (
                        <a
                          href={`mailto:${contact.email}`}
                          className="mt-1 inline-flex items-center gap-2 text-sm font-medium text-slate-600 hover:text-blue-700"
                        >
                          <Mail className="h-4 w-4 text-cyan-600" />
                          {contact.email}
                        </a>
                      )}
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-2">
                    {contact.email && (
                      <a
                        href={`mailto:${contact.email}`}
                        className="inline-flex items-center gap-2 rounded-xl border border-blue-200 bg-white px-3.5 py-2.5 text-sm font-semibold text-blue-700 shadow-sm transition-colors hover:bg-blue-50"
                      >
                        <Mail className="h-4 w-4" />
                        Email
                      </a>
                    )}

                    {contact.phone && (
                      <a
                        href={`tel:${contact.phone}`}
                        className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-cyan-600 to-blue-700 px-3.5 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors hover:from-cyan-700 hover:to-blue-800"
                      >
                        <Phone className="h-4 w-4" />
                        Call
                      </a>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      <ClientQuotations clientId={client.id} />
    </div>
  );
}
