"use client";

import { useId, useRef } from "react";
import {
  Ellipsis,
  KeyRound,
  RefreshCw,
  Info,
  Plug,
} from "lucide-react";

import { Button } from "@/components/ui/button";

type SystemActionsProps = {
  name: string;
  canRotate: boolean;
  canCheck: boolean;
  canConnect?: boolean;
  onRotate: () => void;
  onCheck: () => void;
  onDetails: () => void;
  onConnect?: () => void;
};

export function SystemActions({
  name,
  canRotate,
  canCheck,
  canConnect,
  onRotate,
  onCheck,
  onDetails,
  onConnect,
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
    <div className="flex items-center gap-2 whitespace-nowrap">
      {canRotate ? (
        <Button
          size="sm"
          aria-label={`Change password for ${name}`}
          onClick={onRotate}
        >
          <KeyRound size={14} aria-hidden="true" />
          Change password
        </Button>
      ) : canConnect && onConnect ? (
        <Button
          size="sm"
          variant="secondary"
          onClick={onConnect}
        >
          <Plug size={14} aria-hidden="true" />
          Connect system
        </Button>
      ) : canCheck ? (
        <Button
          size="sm"
          variant="secondary"
          aria-label={`Check connection for ${name}`}
          onClick={onCheck}
        >
          <RefreshCw size={14} aria-hidden="true" />
          Check connection
        </Button>
      ) : (
        <Button
          size="sm"
          variant="secondary"
          aria-label={`View issue for ${name}`}
          onClick={onDetails}
        >
          <Info size={14} aria-hidden="true" />
          View issue
        </Button>
      )}

      <button
        ref={trigger}
        type="button"
        popoverTarget={id}
        aria-label={`More actions for ${name}`}
        title={`More actions for ${name}`}
        onClick={() => {
          const button = trigger.current;
          const menu = panel.current;

          if (!button || !menu) return;

          const rect = button.getBoundingClientRect();

          menu.style.top = `${Math.max(
            8,
            Math.min(rect.bottom + 6, window.innerHeight - 160)
          )}px`;

          menu.style.left = `${Math.max(
            8,
            rect.right - 230
          )}px`;
        }}
        className="inline-flex size-8 shrink-0 items-center
          justify-center rounded-control border border-line
          bg-surface text-gray-600 hover:bg-gray-100
          focus-visible:outline-2 focus-visible:outline-brand-600"
      >
        <Ellipsis size={18} aria-hidden="true" />
      </button>

      <div
        ref={panel}
        id={id}
        popover="auto"
        aria-label={`More actions for ${name}`}
        className="fixed inset-auto m-0 w-[230px]
          max-w-[calc(100vw-16px)] rounded-xl
          border border-line bg-surface p-1.5 shadow-xl"
      >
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
    </div>
  );
}
