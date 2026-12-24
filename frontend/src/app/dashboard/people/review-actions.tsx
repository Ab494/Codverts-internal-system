"use client";

import { useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { firstError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { recordDecision, type ReviewAction } from "@/lib/employment-change-api";
import css from "./request-panel.module.css";

const labels = {
  approved: "Approve",
  returned: "Return for correction",
  rejected: "Reject",
  withdrawn: "Withdraw",
};

const explanations = {
  approved: "If the effective date has arrived, approval can update the employee’s record immediately. Future changes are scheduled.",
  returned: "The requester must save a revised proposal before submitting again.",
  rejected: "This closes the request. The requester cannot edit it again.",
  withdrawn: "This stops the review. Save a new revision before resubmitting.",
};

interface Props {
  submission: number;
  version: number;
  reviewer: boolean;
  withdraw: boolean;
  canOverride: boolean;
  reference: string;
  employee: string;
  effective: string;
  finish: (message: string) => void;
}

export function ReviewActions({ submission, version, reviewer, withdraw, canOverride,
  reference, employee, effective, finish }: Props) {
  const [choice, choose] = useState<ReviewAction | null>(null);
  const canDecide = reviewer || canOverride;
  const override = !reviewer && canOverride && choice !== "withdrawn";
  const [comment, write] = useState("");
  const locked = useRef(false);
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: (action: ReviewAction) => recordDecision(submission, version, action, comment.trim(), override),
    retry: false, gcTime: 0,
    onSuccess: (message) => {
      finish(override ? "Admin override · " + message : message);
      void client.invalidateQueries({ queryKey: ["people"] });
      void client.invalidateQueries({ queryKey: ["change-detail"], refetchType: "none" });
      void client.invalidateQueries({ predicate: ({ queryKey }) =>
        /^(employment|position)/.test(String(queryKey[0])) });
    },
  });
  if (save.isError) return <p role="alert">{firstError(save.error)} Reload this page to check the
    current status before trying again.</p>;
  if (!choice) return <div className={css.actions}>
    {withdraw && <Button className={css.withdrawn} onClick={() => choose("withdrawn")}>Withdraw request</Button>}
    {canDecide && <>
      <Button className={css.returned} onClick={() => choose("returned")}>Return for correction</Button>
      <Button className={css.rejected} onClick={() => choose("rejected")}>Reject</Button>
      <Button className={css.approved} onClick={() => choose("approved")}>Approve</Button>
    </>}
  </div>;
  if (choice === "withdrawn" ? !withdraw : !canDecide) {
    return <p role="alert">Reload this page to check your access.</p>;
  }
  const required = override || choice === "returned" || choice === "rejected";
  const busy = save.isPending || save.isSuccess;
  const blocked = busy || (required && !comment.trim());
  return <section className={css.decision} aria-label="Confirm employment decision">
    <h3>{labels[choice]} · {reference} · {employee}</h3>
    {override && <p>You’re deciding as an administrator. Your name, decision and reason will be recorded.</p>}
    <p>Effective {formatDate(effective + "T12:00:00")}. {explanations[choice]}</p>
    {required && <label>
      Reason (required)
      <textarea rows={3} maxLength={2000} required={required} value={comment}
        disabled={busy} onChange={(event) => write(event.target.value)} />
    </label>}
    <div className={css.actions}>
      <Button variant="secondary" disabled={busy} onClick={() => { choose(null); write(""); }}>Go back</Button>
      <Button className={css[choice]} disabled={blocked} onClick={() => {
        if (blocked || locked.current) return;
        locked.current = true;
        save.mutate(choice);
      }}>{busy ? "Saving…" : { approved: "Confirm approval", rejected: "Confirm rejection", returned: "Confirm return", withdrawn: "Confirm withdrawal" }[choice]}</Button>
    </div>
  </section>;
}
