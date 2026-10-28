"use client";

import { useState } from "react";
import { Check, Copy, Download, Printer } from "lucide-react";
import { copyRows, downloadCsv, printRows, type ExportColumn } from "@/lib/export";
import { Button } from "./button";

export const PAGE_SIZES = [10, 25, 50, 100];

export function PageSizeSelect({
  value,
  onChange,
}: {
  value: number;
  onChange: (size: number) => void;
}) {
  return (
    <label className="flex items-center gap-2 text-sm text-muted">
      Show
      <select
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="rounded-control border border-gray-300 bg-surface px-2 py-1.5 text-sm text-ink focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
      >
        {PAGE_SIZES.map((n) => (
          <option key={n} value={n}>
            {n}
          </option>
        ))}
      </select>
      entries
    </label>
  );
}

export function ExportButtons<T>({
  columns,
  rows,
  filename,
  title,
}: {
  columns: ExportColumn<T>[];
  rows: T[];
  filename: string;
  title: string;
}) {
  const [copied, setCopied] = useState(false);
  const disabled = rows.length === 0;

  async function handleCopy() {
    try {
      await copyRows(columns, rows);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard can be blocked; nothing useful to show */
    }
  }

  return (
    <div className="flex items-center gap-2">
      <Button variant="secondary" size="sm" disabled={disabled} onClick={handleCopy}>
        {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
        {copied ? "Copied" : "Copy"}
      </Button>
      <Button variant="secondary" size="sm" disabled={disabled} onClick={() => downloadCsv(filename, columns, rows)}>
        <Download className="h-3.5 w-3.5" />
        CSV
      </Button>
      <Button variant="secondary" size="sm" disabled={disabled} onClick={() => printRows(title, columns, rows)}>
        <Printer className="h-3.5 w-3.5" />
        Print
      </Button>
    </div>
  );
}
