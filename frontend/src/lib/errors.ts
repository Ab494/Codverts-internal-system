/** Turn an axios/DRF error into one readable message. */
export function firstError(err: unknown): string {
  const data = (err as { response?: { data?: unknown } })?.response?.data;
  if (!data) return "Something went wrong.";
  if (typeof data === "string") return "Request failed.";
  const record = data as Record<string, unknown>;
  const key = Object.keys(record)[0];
  if (!key) return "Request failed.";
  const val = record[key];
  const msg = Array.isArray(val) ? String(val[0]) : String(val);
  return key === "non_field_errors" || key === "detail" ? msg : `${key}: ${msg}`;
}
