"use client";

import { useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { firstError } from "@/lib/errors";
import { createPosition, type PositionRow } from "@/lib/positions-api";
import ui from "./workspace.module.css";
import styles from "./add-position.module.css";

interface Props {
  departments: { id: number; name: string }[] | undefined;
  department: string;
  onCreated: (position: PositionRow) => void;
}

export function AddPosition({ departments, department, onCreated }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [title, setTitle] = useState("");
  const [scope, setScope] = useState("");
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
    setScope(
      department === "global" ||
      departments?.some((d) => String(d.id) === department)
        ? department
        : ""
    );
    dialog.current?.showModal();
  }

  const selected = departments?.find((d) => String(d.id) === scope);
  const valid = !!title.trim() && (scope === "global" || !!selected);

  return (
    <>
      <Button type="button" className={ui.add} onClick={open}>
        <Plus size={18} aria-hidden="true" /> Add position
      </Button>

      <dialog
        ref={dialog}
        aria-labelledby="position-heading"
        className={styles.modal}
        onCancel={(event) => {
          if (save.isPending) event.preventDefault();
        }}
      >
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (!valid || save.isPending) return;

            save.mutate({
              title: title.trim(),
              department: selected?.id ?? null,
              description: "",
            });
          }}
        >
          <div className={styles.header}>
            <h2 id="position-heading">New position</h2>

            <button
              type="button"
              className={styles.closeIcon}
              aria-label="Close dialog"
              disabled={save.isPending}
              onClick={() => dialog.current?.close()}
            >
              <X size={21} aria-hidden="true" />
            </button>
          </div>

          <div className={styles.body}>
            <fieldset
              className={styles.fields}
              disabled={save.isPending}
            >
              <label>
                Department
                <select
                  required
                  value={scope}
                  onChange={(event) => setScope(event.target.value)}
                >
                  <option value="">---------</option>
                  <option value="global">
                    Global (all departments)
                  </option>

                  {departments?.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
                </select>
              </label>

              <label>
                Name
                <input
                  required
                  maxLength={120}
                  value={title}
                  onChange={(event) => setTitle(event.target.value)}
                />
              </label>
            </fieldset>

            {!departments && (
              <p role="alert" className={styles.error}>
                Department list unavailable. Close this form and retry.
              </p>
            )}

            {save.isError && (
              <p role="alert" className={styles.error}>
                {firstError(save.error)}
              </p>
            )}
          </div>

          <div className={styles.footer}>
            <Button
              type="button"
              variant="secondary"
              disabled={save.isPending}
              onClick={() => dialog.current?.close()}
            >
              Close
            </Button>

            <Button
              type="submit"
              className={styles.save}
              disabled={!valid || save.isPending}
            >
              {save.isPending ? "Saving…" : "Save"}
            </Button>
          </div>
        </form>
      </dialog>
    </>
  );
}
