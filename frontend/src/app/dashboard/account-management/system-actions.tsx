"use client";

import { useId, useRef } from "react";
import {
  Ellipsis,
  KeyRound,
  RefreshCw,
  Info,
} from "lucide-react";

type SystemActionsProps = {
  name: string;
  canRotate: boolean;
  canCheck: boolean;
  onRotate: () => void;
  onCheck: () => void;
  onDetails: () => void;
};

export function SystemActions({
  name,
  canRotate,
  canCheck,
  onRotate,
  onCheck,
  onDetails,
}: SystemActionsProps) {
  const id = useId();
  const panel = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);

  const actionClass =
    "flex w-full items-center gap-3 rounded-control px-3 py-2 " +
    "text-left text-xs text-gray-700 transition-colors " +
    "hover:bg-gray-100 focus-visible:outline-2 " +
    "focus-visible:outline-brand-600";

  function runAction(action: () => void) {
    panel.current?.hidePopover();
    trigger.current?.focus();
    action();
  }

  return (
    <>
      <button
        ref={trigger}
        type="button"
        popoverTarget={id}
        aria-label={`Actions for ${name}`}
        title={`Actions for ${name}`}
        onClick={() => {
          const button = trigger.current;
          const menu = panel.current;

          if (!button || !menu) return;

          const rect = button.getBoundingClientRect();

          menu.style.top = `${Math.max(
            8,
            Math.min(rect.bottom + 6, window.innerHeight - 200)
          )}px`;

          menu.style.left = `${Math.max(
            8,
            rect.right - 230
          )}px`;
        }}
        className="inline-flex size-8 items-center justify-center
          rounded-control border border-line bg-surface
          text-gray-600 transition-colors hover:bg-gray-100
          focus-visible:outline-2 focus-visible:outline-brand-600"
      >
        <Ellipsis size={18} aria-hidden="true" />
      </button>

      <div
        ref={panel}
        id={id}
        popover="auto"
        aria-label={`Available actions for ${name}`}
        className="fixed inset-auto m-0 w-[230px] max-w-[calc(100vw-16px)]
          rounded-xl border border-line bg-surface p-1.5 shadow-xl"
      >
        <p className="px-3 py-2 text-xs font-medium text-muted">
          System actions
        </p>

        {canRotate && (
          <button
            type="button"
            className={actionClass}
            onClick={() => runAction(onRotate)}
          >
            <KeyRound size={16} aria-hidden="true" />
            Change password
          </button>
        )}

        {canCheck && (
          <button
            type="button"
            className={actionClass}
            onClick={() => runAction(onCheck)}
          >
            <RefreshCw size={16} aria-hidden="true" />
            Check connection
          </button>
        )}

        <button
          type="button"
          className={actionClass}
          onClick={() => runAction(onDetails)}
        >
          <Info size={16} aria-hidden="true" />
          View details
        </button>
      </div>
    </>
  );
}
