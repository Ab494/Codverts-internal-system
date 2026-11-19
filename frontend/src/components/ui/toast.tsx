"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";

interface Toast {
  id: number;
  text: string;
}

const ToastContext = createContext<(text: string) => void>(() => {});

/** Push a toast by hand. Successful mutations also toast on their own (see ToastProvider). */
export function useToast() {
  return useContext(ToastContext);
}

/**
 * Shows a toast whenever a mutation succeeds. A mutation can set its own text with
 * `meta: { success: "..." }`, or opt out with `meta: { silent: true }`.
 */
export function ToastProvider({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();
  const [toasts, setToasts] = useState<Toast[]>([]);
  const nextId = useRef(1);

  const push = useCallback((text: string) => {
    const id = nextId.current++;
    setToasts((list) => [...list, { id, text }]);
    setTimeout(() => setToasts((list) => list.filter((t) => t.id !== id)), 4000);
  }, []);

  useEffect(() => {
    return qc.getMutationCache().subscribe((event) => {
      if (event.type !== "updated" || event.action.type !== "success") return;
      const meta = event.mutation.meta as Record<string, unknown> | undefined;
      if (meta?.silent) return;
      push(typeof meta?.success === "string" ? meta.success : "Saved.");
    });
  }, [qc, push]);

  return (
    <ToastContext.Provider value={push}>
      {children}
      <div
        role="status"
        aria-live="polite"
        className="pointer-events-none fixed bottom-4 right-4 z-[60] flex flex-col gap-2"
      >
        {toasts.map((t) => (
          <div
            key={t.id}
            className="pointer-events-auto rounded-card bg-gray-900 px-4 py-2.5 text-sm text-white shadow-lg"
          >
            ✓ {t.text}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
