"use client";

import { useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { firstError } from "@/lib/errors";
import { createPosition, type PositionRow } from "@/lib/positions-api";
import ui from "./workspace.module.css";

interface Props {
  departments: { id: number; name: string }[] | undefined;
  department: string;
  onCreated: (position: PositionRow) => void;
}

export function AddPosition({ departments, department, onCreated }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [title, setTitle] = useState("");
  const [scope, setScope] = useState("");
  const [description, setDescription] = useState("");
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: createPosition,
    retry: false,
    onSuccess: (row) => {
      void client.invalidateQueries({ queryKey: ["people", "positions"] });
      void client.invalidateQueries({ queryKey: ["employment-options"] });
      dialog.current?.close();
      onCreated(row);
    },
  });

  function open() {
    save.reset();
    setTitle("");
    setDescription("");
    setScope(department === "global" || departments?.some((d) => String(d.id) === department)
      ? department : "");
    dialog.current?.showModal();
  }

  const selected = departments?.find((d) => String(d.id) === scope);
  const valid = !!title.trim() && (scope === "global" || !!selected);
  return (
    <>
      <Button type="button" className={ui.add} onClick={open}>
        <Plus size={18} aria-hidden="true" /> Add position
      </Button>
      <dialog ref={dialog} aria-labelledby="position-heading" className={ui.dialog}
        onCancel={(event) => { if (save.isPending) event.preventDefault(); }}>
        <form onSubmit={(event) => {
          event.preventDefault();
          if (!valid || save.isPending) return;
          save.mutate({
            title: title.trim(), department: selected?.id ?? null, description: description.trim(),
          });
        }}>
          <h2 id="position-heading">Add position</h2>
          <fieldset disabled={save.isPending}>
            <label>Position title
              <input required maxLength={120} placeholder="e.g. Software Engineer"
                value={title} onChange={(event) => setTitle(event.target.value)} />
            </label>
            <label>Department
              <select required value={scope} onChange={(event) => setScope(event.target.value)}>
                <option value="">Choose department</option>
                <option value="global">Global (all departments)</option>
                {departments?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
            </label>
            {!departments && <p>Department list unavailable. Close this form and retry the department list.</p>}
            <label>Description (optional)
              <textarea rows={4} maxLength={4000} value={description}
                onChange={(event) => setDescription(event.target.value)} />
            </label>
          </fieldset>
          <p>The position code is generated automatically. Authorized headcount starts unset.</p>
          {save.isError && <p role="alert">{firstError(save.error)}</p>}
          <div className={ui.actions}>
            <Button type="button" variant="secondary" disabled={save.isPending}
              onClick={() => dialog.current?.close()}>Cancel</Button>
            <Button type="submit" disabled={!valid || save.isPending}>
              {save.isPending ? "Creating…" : "Create position"}
            </Button>
          </div>
        </form>
      </dialog>
    </>
  );
}
