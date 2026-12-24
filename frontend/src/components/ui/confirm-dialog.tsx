"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";
import { AlertTriangle, Info, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import styles from "./modal.module.css";

export interface ConfirmOptions {
  title: string;
  message?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  danger?: boolean;
}

interface DialogProps extends ConfirmOptions {
  onConfirm: () => void;
  onCancel: () => void;
}

function ConfirmDialog({
  title,
  message,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  danger,
  onConfirm,
  onCancel,
}: DialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const messageId = useId();
  const Icon = danger ? AlertTriangle : Info;

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (!dialog.open) dialog.showModal();

    return () => {
      if (dialog.open) dialog.close();
    };
  }, []);

  return (
    <dialog
      ref={dialogRef}
      role="alertdialog"
      aria-labelledby={titleId}
      aria-describedby={message ? messageId : undefined}
      className={styles.modal}
      style={{ width: "min(480px, calc(100vw - 32px))" }}
      onCancel={(event) => {
        event.preventDefault();
        event.stopPropagation();
        onCancel();
      }}
      onMouseDown={(event) => {
        if (event.target !== event.currentTarget) return;

        const { left, right, top, bottom } =
          event.currentTarget.getBoundingClientRect();

        if (
          event.clientX < left ||
          event.clientX > right ||
          event.clientY < top ||
          event.clientY > bottom
        ) {
          onCancel();
        }
      }}
    >
      <div className={styles.container}>
        <header className={styles.header}>
          <h2 id={titleId}>{title}</h2>

          <button
            type="button"
            aria-label="Close dialog"
            className={styles.closeIcon}
            onClick={onCancel}
          >
            <X size={21} aria-hidden="true" />
          </button>
        </header>

        {message && (
          <div className={styles.body}>
            <div className="flex items-start gap-3">
              <Icon
                size={22}
                aria-hidden="true"
                className={`mt-0.5 shrink-0 ${
                  danger ? "text-red-600" : "text-[#075b80]"
                }`}
              />

              <p
                id={messageId}
                className="min-w-0 whitespace-pre-wrap text-sm leading-relaxed text-gray-700"
              >
                {message}
              </p>
            </div>
          </div>
        )}

        <footer className={styles.footer}>
          <Button variant="secondary" autoFocus onClick={onCancel}>
            {cancelLabel}
          </Button>

          <Button
            variant={danger ? "danger" : "primary"}
            onClick={onConfirm}
          >
            {confirmLabel}
          </Button>
        </footer>
      </div>
    </dialog>
  );
}

export function useConfirm() {
  const [state, setState] = useState<
    (ConfirmOptions & { onConfirm: () => void }) | null
  >(null);

  const confirm = useCallback(
    (options: ConfirmOptions, onConfirm: () => void) => {
      setState({ ...options, onConfirm });
    },
    []
  );

  const close = useCallback(() => setState(null), []);

  const confirmDialog = state ? (
    <ConfirmDialog
      {...state}
      onCancel={close}
      onConfirm={() => {
        const run = state.onConfirm;
        setState(null);
        run();
      }}
    />
  ) : null;

  return { confirm, confirmDialog };
}
