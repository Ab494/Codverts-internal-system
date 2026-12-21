"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { firstError } from "@/lib/errors";
import { changePosition, type NewPosition, type PositionAction, type PositionRow } from "@/lib/positions-api";
import ui from "./workspace.module.css";

export interface Selection {
  row: PositionRow;
  action: PositionAction;
}

interface Props extends Selection {
  departments: { id: number; name: string }[] | undefined;
  onDismiss: () => void;
  onSaved: (row: PositionRow) => void;
}

const labels = { edit: "Edit", deactivate: "Deactivate", reactivate: "Reactivate" };

export function PositionActionDialog({ row, action, departments, onDismiss, onSaved }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const client = useQueryClient();
  const editing = action === "edit";
  const retiring = action === "deactivate";
  const occupied = row.current_assignments > 0;
  const blocked = retiring && occupied;
  const [reason, setReason] = useState("");
  const [title, setTitle] = useState(row.title);
  const [scope, setScope] = useState(String(row.department ?? "global"));
  const [description, setDescription] = useState(row.description);
  const selected = departments?.find((item) => String(item.id) === scope);
  const originalScope = String(row.department ?? "global");
  const changes: Partial<NewPosition> = {};
  if (editing) {
    if (title !== row.title) changes.title = title.trim().replace(/\s+/g, " ");
    if (scope !== originalScope) changes.department = scope === "global" ? null : selected?.id;
    if (description !== row.description) changes.description = description.trim();
  }
  const validEdit = !!title.trim() && (scope === originalScope || scope === "global" || !!selected)
    && Object.keys(changes).length > 0;

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  const save = useMutation({
    mutationFn: changePosition,
    retry: false,
    onSuccess: (updated) => {
      void client.invalidateQueries({ queryKey: ["people", "positions"] });
      void client.invalidateQueries({ queryKey: ["employment-options"] });
      void client.invalidateQueries({ queryKey: ["employment-preview"] });
      onSaved(updated);
    },
    onError: () => {
      // Refresh the register behind the form. Keep the original timestamp on retries.
      void client.invalidateQueries({ queryKey: ["people", "positions"] });
    },
  });
  const ready = !blocked && !!reason.trim() && (!editing || validEdit) && !save.isPending;

  return (
    <dialog ref={dialog} className={ui.dialog} aria-labelledby="position-action-heading"
      onCancel={(e) => { e.preventDefault(); if (!save.isPending) onDismiss(); }}>
      <form onSubmit={(e) => {
        e.preventDefault();
        if (ready) save.mutate({ row, action, reason, changes });
      }}>
        <h2 id="position-action-heading">{labels[action]} position</h2>
        <p className={ui.context}>{row.title} · {row.position_code} · {row.department_name ?? "Global"}</p>
        {blocked ? (
          <p role="alert">Reassign the {row.current_assignments} current {row.current_assignments === 1 ? "employee" : "employees"} before deactivating this position.</p>
        ) : (
          <fieldset disabled={save.isPending}>
            {editing ? (
              <>
                <label>Position title
                  <input required maxLength={120} value={title} disabled={occupied}
                    onChange={(e) => setTitle(e.target.value)} />
                </label>
                <label>Department
                  <select value={scope} disabled={occupied || !departments} onChange={(e) => setScope(e.target.value)}>
                    <option value="global">Global (all departments)</option>
                    {row.department !== null && !departments?.some((d) => d.id === row.department) &&
                      <option value={originalScope}>{row.department_name}</option>}
                    {departments?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                  </select>
                </label>
                <p>{occupied ? "Only the description can change while employees hold this position."
                  : "Existing employment history, capacity records or change requests can prevent a rename or department move."}</p>
                <label>Description
                  <textarea rows={3} maxLength={4000} value={description} onChange={(e) => setDescription(e.target.value)} />
                </label>
              </>
            ) : (
              <p>{retiring ? "This position will be unavailable for new assignments. Its history will remain available."
                : "This position will be available for new assignments again."}</p>
            )}
            <label>Reason for change
              <textarea required rows={2} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
            </label>
            <p>The reason will be recorded in the audit log.</p>
          </fieldset>
        )}
        {save.isError && <p role="alert">{firstError(save.error)}</p>}
        <div className={ui.actions}>
          <Button type="button" variant="secondary" disabled={save.isPending} onClick={onDismiss}>
            {blocked ? "Close" : "Cancel"}
          </Button>
          {!blocked && <Button type="submit" disabled={!ready} className={retiring ? ui.retire : undefined}>
            {save.isPending ? "Saving…" : editing ? "Save changes" : labels[action] + " position"}
          </Button>}
        </div>
      </form>
    </dialog>
  );
}
