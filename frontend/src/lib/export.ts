/** Copy / CSV / Print helpers for table data. They export the rows passed in. */

export interface ExportColumn<T> {
  header: string;
  value: (row: T) => string;
}

function matrix<T>(columns: ExportColumn<T>[], rows: T[]): string[][] {
  return [columns.map((c) => c.header), ...rows.map((r) => columns.map((c) => c.value(r) ?? ""))];
}

function csvCell(value: string): string {
  return /[",\n\r]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
}

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export async function copyRows<T>(columns: ExportColumn<T>[], rows: T[]): Promise<void> {
  const text = matrix(columns, rows)
    .map((r) => r.join("\t"))
    .join("\n");
  await navigator.clipboard.writeText(text);
}

export function downloadCsv<T>(filename: string, columns: ExportColumn<T>[], rows: T[]): void {
  const csv = matrix(columns, rows)
    .map((r) => r.map(csvCell).join(","))
    .join("\r\n");
  const blob = new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename.endsWith(".csv") ? filename : `${filename}.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function printRows<T>(title: string, columns: ExportColumn<T>[], rows: T[]): void {
  const [head, ...body] = matrix(columns, rows);
  const html = `<!doctype html><html><head><meta charset="utf-8"><title>${escapeHtml(title)}</title>
<style>
  body{font:13px/1.4 system-ui,sans-serif;color:#111;margin:24px}
  h1{font-size:16px;margin:0 0 12px}
  table{border-collapse:collapse;width:100%}
  th,td{border:1px solid #d1d5db;padding:6px 8px;text-align:left}
  th{background:#f3f4f6}
</style></head><body>
<h1>${escapeHtml(title)}</h1>
<table><thead><tr>${head.map((h) => `<th>${escapeHtml(h)}</th>`).join("")}</tr></thead>
<tbody>${body.map((r) => `<tr>${r.map((c) => `<td>${escapeHtml(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>
</body></html>`;
  const w = window.open("", "_blank");
  if (!w) return;
  w.document.write(html);
  w.document.close();
  w.focus();
  w.print();
}
