"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Info } from "lucide-react";

export interface ConfirmOptions {
  title: string;
  message?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  /** Red confirm button, for actions that cannot be undone. */
  danger?: boolean;
}

interface DialogProps extends ConfirmOptions {
  onConfirm: () => void;
  onCancel: () => void;
}

function ConfirmDialog({ title, message, confirmLabel = "Confirm", cancelLabel = "Cancel", danger, onConfirm, onCancel }: DialogProps) {
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onCancel();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onCancel]);

  const Icon = danger ? AlertTriangle : Info;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onCancel();
      }}
    >
      <div
        role="alertdialog"
        aria-modal="true"
        aria-label={title}
        className="w-full max-w-md rounded-card border border-line bg-surface p-5 shadow-xl"
      >
        <div className="flex items-start gap-4">
          <div
            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full ${
              danger ? "bg-red-50 text-red-600" : "bg-brand-50 text-brand-600"
            }`}
          >
            <Icon className="h-5 w-5" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-ink">{title}</h2>
            {message && <p className="mt-1 text-[0.9rem] leading-6 text-gray-600">{message}</p>}
          </div>
        </div>
        <div className="mt-5 flex flex-wrap justify-end gap-2">
          <button
            type="button"
            onClick={onCancel}
            className="rounded-control border border-line bg-surface px-4 py-2 text-[0.9rem] font-medium text-ink hover:bg-gray-50"
          >
            {cancelLabel}
          </button>
          <button
            type="button"
            autoFocus
            onClick={onConfirm}
            className={`rounded-control px-4 py-2 text-[0.9rem] font-medium text-white hover:opacity-90 ${
              danger ? "bg-red-600" : "bg-brand-600"
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

/** Replaces window.confirm. Call confirm(options, onConfirm) and render {confirmDialog} once in the page. */
export function useConfirm() {
  const [state, setState] = useState<(ConfirmOptions & { onConfirm: () => void }) | null>(null);

  const confirm = useCallback((options: ConfirmOptions, onConfirm: () => void) => {
    setState({ ...options, onConfirm });
  }, []);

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
