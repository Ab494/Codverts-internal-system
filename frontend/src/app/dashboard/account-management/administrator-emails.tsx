"use client";

import { useRef, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/field";
import { Modal } from "@/components/ui/modal";
import {
  fetchAdministratorEmails,
  createAdministratorEmail,
  updateAdministratorEmail,
  setDefaultAdministratorEmail,
  type AdministratorEmail,
} from "@/lib/account-management-api";
import { firstError } from "@/lib/errors";
import { PasswordField } from "./workspace";

type EmailDialog =
  | { type: "add" }
  | { type: "edit"; entry: AdministratorEmail }
  | { type: "default"; entry: AdministratorEmail };

export function AdministratorEmails({ operatorId }: {
  operatorId: number;
}) {
  const queryClient = useQueryClient();
  const queryKey = [
    "account-management", "administrator-emails", operatorId,
  ];

  const emails = useQuery({
    queryKey,
    queryFn: ({ signal }) => fetchAdministratorEmails(signal),
  });

  const [dialog, setDialog] = useState<EmailDialog>();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const submitting = useRef(false);

  function openDialog(value: EmailDialog) {
    setError("");
    setNotice("");
    setDialog(value);
  }

  function closeDialog() {
    if (submitting.current) return;
    setDialog(undefined);
    setError("");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!dialog || submitting.current) return;

    const form = event.currentTarget;
    const data = new FormData(form);
    const password = String(data.get("current_password") ?? "");

    const passwordInput = form.elements.namedItem("current_password");
    if (passwordInput instanceof HTMLInputElement) {
      passwordInput.value = "";
    }

    submitting.current = true;
    setPending(true);
    setError("");

    try {
      if (dialog.type === "default") {
        await setDefaultAdministratorEmail(dialog.entry.id, password);
        setNotice("Default administrator email updated.");
      } else {
        const fields = {
          email: String(data.get("email") ?? "").trim(),
          label: String(data.get("label") ?? "").trim(),
          is_active: data.get("is_active") === "true",
          current_password: password,
        };

        if (dialog.type === "add") {
          await createAdministratorEmail(fields);
          setNotice("Administrator email added.");
        } else {
          await updateAdministratorEmail(dialog.entry.id, fields);
          setNotice("Administrator email updated.");
        }
      }

      setDialog(undefined);
      await queryClient.invalidateQueries({ queryKey });
    } catch (err) {
      setError(firstError(err));
    } finally {
      submitting.current = false;
      setPending(false);
    }
  }

  const entry = dialog && dialog.type !== "add"
    ? dialog.entry
    : undefined;

  return (
    <Card className="min-w-0 space-y-3 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-semibold">Administrator Emails</h2>
        <Button
          size="sm"
          disabled={emails.isFetching || emails.isError || pending}
          onClick={() => openDialog({ type: "add" })}
        >
          <Plus size={15} />
          Add Email
        </Button>
      </div>

      {notice && (
        <p role="status" className="text-sm text-green-700">
          {notice}
        </p>
      )}

      {emails.isPending && (
        <p role="status" className="text-sm text-muted">
          Loading administrator emails…
        </p>
      )}

      {emails.isError && (
        <div role="alert" className="flex items-center gap-3 text-sm">
          Could not load administrator emails.
          <Button
            size="sm"
            variant="secondary"
            onClick={() => void emails.refetch()}
          >
            Retry
          </Button>
        </div>
      )}

      {emails.data && !emails.isError && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr>
                <th>Email</th>
                <th>Label</th>
                <th>Status</th>
                <th>Default</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {emails.data.map((row) => (
                <tr key={row.id}>
                  <td className="break-all">{row.email}</td>
                  <td>{row.label || "Not specified"}</td>
                  <td>
                    <span className={`inline-flex rounded-sm px-2 py-1 text-xs font-medium text-white ${
                      row.is_active ? "bg-green-700" : "bg-slate-500"
                    }`}>
                      {row.is_active ? "Active" : "Inactive"}
                    </span>
                  </td>
                  <td>{row.is_default ? "Yes" : "No"}</td>
                  <td>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={pending || emails.isFetching}
                        onClick={() => openDialog({
                          type: "edit", entry: row,
                        })}
                      >
                        Edit
                      </Button>
                      {row.is_active && !row.is_default && (
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={pending || emails.isFetching}
                          onClick={() => openDialog({
                            type: "default", entry: row,
                          })}
                        >
                          Set Default
                        </Button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}

              {!emails.data.length && (
                <tr>
                  <td colSpan={5} className="text-center text-muted">
                    No administrator emails configured.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {dialog && (
        <Modal
          title={
            dialog.type === "add"
              ? "Add Administrator Email"
              : dialog.type === "edit"
                ? "Edit Administrator Email"
                : "Set Default Administrator"
          }
          onClose={closeDialog}
          footer={
            <>
              <Button
                variant="secondary"
                disabled={pending}
                onClick={closeDialog}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                form="administrator-email-form"
                disabled={pending}
              >
                {pending ? "Saving…" : "Save"}
              </Button>
            </>
          }
        >
          <form
            id="administrator-email-form"
            onSubmit={submit}
            className="space-y-4"
          >
            {dialog.type === "default" ? (
              <p className="text-sm">
                Set <strong>{entry?.email}</strong> as the default
                saved administrator email?
              </p>
            ) : (
              <>
                <label className="block space-y-1 text-sm">
                  <span>Email address</span>
                  <Input
                    name="email"
                    type="email"
                    defaultValue={entry?.email ?? ""}
                    maxLength={254}
                    required
                    disabled={pending}
                  />
                </label>

                <label className="block space-y-1 text-sm">
                  <span>Label (optional)</span>
                  <Input
                    name="label"
                    defaultValue={entry?.label ?? ""}
                    maxLength={100}
                    disabled={pending}
                  />
                </label>

                <label className="block space-y-1 text-sm">
                  <span>Status</span>
                  <Select
                    name="is_active"
                    defaultValue={String(entry?.is_active ?? true)}
                    disabled={pending || entry?.is_default}
                  >
                    <option value="true">Active</option>
                    {!entry?.is_default && (
                      <option value="false">Inactive</option>
                    )}
                  </Select>
                  {entry?.is_default && (
                    <input type="hidden" name="is_active" value="true" />
                  )}
                </label>
              </>
            )}

            <PasswordField
              label="Ops password"
              name="current_password"
              autoComplete="current-password"
              maxLength={1024}
              disabled={pending}
            />

            {error && (
              <p role="alert" className="text-sm text-red-700">
                {error}
              </p>
            )}
          </form>
        </Modal>
      )}
    </Card>
  );
}
