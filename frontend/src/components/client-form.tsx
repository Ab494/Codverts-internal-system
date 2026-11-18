"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button, buttonClass } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/field";
import { ClientPayload, createClient, updateClient } from "@/lib/clients-api";
import { firstError } from "@/lib/errors";
import type { ClientDetail } from "@/lib/types";

/** Add a leading https:// when someone types a bare domain, which the API would reject. */
function normalizeWebsite(value: string) {
  const v = value.trim();
  return v && !/^https?:\/\//i.test(v) ? `https://${v}` : v;
}

/** New client (no prop) or edit an existing one (pass the client). */
export function ClientForm({ client }: { client?: ClientDetail }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const primary = client?.contacts.find((c) => c.is_primary) ?? client?.contacts[0];

  const [name, setName] = useState(client?.name ?? "");
  const [industry, setIndustry] = useState(client?.industry ?? "");
  const [website, setWebsite] = useState(client?.website ?? "");
  const [email, setEmail] = useState(client?.email ?? "");
  const [phone, setPhone] = useState(client?.phone ?? "");
  const [address, setAddress] = useState(client?.address ?? "");
  const [cFirst, setCFirst] = useState(primary?.first_name ?? "");
  const [cLast, setCLast] = useState(primary?.last_name ?? "");
  const [cTitle, setCTitle] = useState(primary?.job_title ?? "");
  const [cEmail, setCEmail] = useState(primary?.email ?? "");
  const [cPhone, setCPhone] = useState(primary?.phone ?? "");
  const [error, setError] = useState("");

  const mutation = useMutation({
    mutationFn: (payload: ClientPayload) => (client ? updateClient(client.id, payload) : createClient(payload)),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: ["clients"] });
      queryClient.invalidateQueries({ queryKey: ["client"] });
      router.push(`/dashboard/clients/${saved.id}`);
    },
    onError: (err) => setError(firstError(err)),
  });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    const contactFilled = [cFirst, cLast, cTitle, cEmail, cPhone].some((v) => v.trim());
    if (contactFilled && !cFirst.trim()) return setError("Enter the contact's first name.");
    mutation.mutate({
      name: name.trim(),
      industry: industry.trim(),
      website: normalizeWebsite(website),
      email: email.trim(),
      phone: phone.trim(),
      address: address.trim(),
      ...(contactFilled
        ? {
            primary_contact: {
              first_name: cFirst.trim(),
              last_name: cLast.trim(),
              job_title: cTitle.trim(),
              email: cEmail.trim(),
              phone: cPhone.trim(),
            },
          }
        : {}),
    });
  }

  return (
    <div className="p-4 sm:p-6">
      <section className="mx-auto max-w-3xl overflow-hidden rounded-card border border-line bg-surface shadow-card">
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <h1 className="text-[19px] font-semibold text-ink">{client ? "Edit client" : "New client"}</h1>
          <Link
            href={client ? `/dashboard/clients/${client.id}` : "/dashboard/clients"}
            className={buttonClass("secondary")}
          >
            Back
          </Link>
        </header>

        <form onSubmit={handleSubmit} className="space-y-6 p-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <Field label="Company name">
                <Input
                  required
                  placeholder="e.g. Acme Ltd"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </Field>
            </div>
            <Field label="Industry">
              <Input value={industry} onChange={(e) => setIndustry(e.target.value)} />
            </Field>
            <Field label="Website">
              <Input placeholder="www.acme.co.ke" value={website} onChange={(e) => setWebsite(e.target.value)} />
            </Field>
            <Field label="Company email">
              <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            </Field>
            <Field label="Company phone">
              <Input value={phone} onChange={(e) => setPhone(e.target.value)} />
            </Field>
            <div className="sm:col-span-2">
              <Field label="Address">
                <Textarea rows={2} value={address} onChange={(e) => setAddress(e.target.value)} />
              </Field>
            </div>
          </div>

          <div>
            <div className="mb-2 flex items-baseline justify-between gap-3">
              <h2 className="text-sm font-medium text-gray-700">Primary contact</h2>
              <span className="text-xs text-muted">Printed as “Attn:” on invoices</span>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="First name">
                <Input value={cFirst} onChange={(e) => setCFirst(e.target.value)} />
              </Field>
              <Field label="Last name">
                <Input value={cLast} onChange={(e) => setCLast(e.target.value)} />
              </Field>
              <Field label="Job title">
                <Input value={cTitle} onChange={(e) => setCTitle(e.target.value)} />
              </Field>
              <Field label="Email">
                <Input type="email" value={cEmail} onChange={(e) => setCEmail(e.target.value)} />
              </Field>
              <Field label="Phone">
                <Input value={cPhone} onChange={(e) => setCPhone(e.target.value)} />
              </Field>
            </div>
          </div>

          {error && <p className="text-sm text-red-600">{error}</p>}

          <div className="flex justify-end gap-2 border-t border-line pt-4">
            <Link
              href={client ? `/dashboard/clients/${client.id}` : "/dashboard/clients"}
              className={buttonClass("secondary")}
            >
              Cancel
            </Link>
            <Button type="submit" disabled={mutation.isPending}>
              {mutation.isPending ? "Saving..." : client ? "Save changes" : "Create client"}
            </Button>
          </div>
        </form>
      </section>
    </div>
  );
}
