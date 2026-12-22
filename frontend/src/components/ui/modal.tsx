"use client";

import { useEffect, useId, useRef } from "react";
import { X } from "lucide-react";
import styles from "./modal.module.css";

export function Modal({
  title,
  onClose,
  children,
  footer,
  size = "md",
}: {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
  footer?: React.ReactNode;
  size?: "md" | "lg";
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();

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
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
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
          onClose();
        }
      }}
      className={`${styles.modal} ${
        size === "lg" ? styles.large : styles.medium
      }`}
    >
      <div className={styles.container}>
        <header className={styles.header}>
          <h2 id={titleId}>{title}</h2>

          <button
            type="button"
            aria-label="Close dialog"
            onClick={onClose}
            className={styles.closeIcon}
          >
            <X size={21} aria-hidden="true" />
          </button>
        </header>

        <div className={styles.body}>
          {children}
        </div>

        {footer && (
          <footer className={styles.footer}>
            {footer}
          </footer>
        )}
      </div>
    </dialog>
  );
}
