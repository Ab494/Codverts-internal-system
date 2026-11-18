export const MEETING_TYPES: [string, string][] = [
  ["internal", "Internal Meeting"],
  ["technical", "Technical Meeting"],
  ["project_review", "Project Review"],
  ["client", "Client Meeting"],
  ["management", "Management Meeting"],
  ["planning", "Planning Meeting"],
  ["training", "Training"],
  ["performance_review", "Performance Review"],
  ["other", "Other"],
];
export const TYPE_LABEL: Record<string, string> = Object.fromEntries(MEETING_TYPES);

export const MEETING_STATUSES: [string, string][] = [
  ["scheduled", "Scheduled"],
  ["completed", "Completed"],
  ["cancelled", "Cancelled"],
];

export const PRIORITIES: [string, string][] = [
  ["low", "Low"],
  ["medium", "Medium"],
  ["high", "High"],
  ["critical", "Critical"],
];

export const ATTENDANCE_STATUSES: [string, string][] = [
  ["not_recorded", "Not recorded"],
  ["attended", "Attended"],
  ["absent", "Absent"],
  ["excused", "Excused"],
];
export const ATTENDANCE_LABEL: Record<string, string> = Object.fromEntries(ATTENDANCE_STATUSES);

export const ATTACHMENT_KINDS: [string, string][] = [
  ["agenda", "Agenda"],
  ["report", "Report"],
  ["presentation", "Presentation"],
  ["supporting", "Supporting document"],
];
export const KIND_LABEL: Record<string, string> = Object.fromEntries(ATTACHMENT_KINDS);
export const ACCEPTED_FILES = ".pdf,.png,.jpg,.jpeg,.docx,.xlsx,.pptx,.doc,.xls,.ppt,.txt,.csv";

export const DEFAULT_ZONE = "Africa/Nairobi";

export function timeZones(): string[] {
  const supported =
    (Intl as unknown as { supportedValuesOf?: (key: string) => string[] }).supportedValuesOf?.("timeZone") ?? [];
  const base = supported.length
    ? supported
    : [
        "Africa/Nairobi", "Africa/Lagos", "Africa/Johannesburg", "Europe/London", "Europe/Paris",
        "America/New_York", "America/Los_Angeles", "Asia/Dubai", "Asia/Kolkata", "Asia/Singapore",
        "Australia/Sydney",
      ];
  return base.includes("UTC") ? base : ["UTC", ...base];
}

export function fmtDate(iso: string, tz: string) {
  return new Date(iso).toLocaleDateString("en-GB", {
    timeZone: tz, weekday: "short", day: "numeric", month: "short", year: "numeric",
  });
}

export function fmtTime(iso: string, tz: string) {
  return new Date(iso).toLocaleTimeString("en-GB", {
    timeZone: tz, hour: "2-digit", minute: "2-digit", hour12: false,
  });
}

export function fmtStamp(iso: string) {
  return new Date(iso).toLocaleString("en-GB", {
    day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

export function fmtSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function zoneParts(date: Date, tz: string) {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: tz, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit",
  }).formatToParts(date);
  const get = (type: string) => Number(parts.find((p) => p.type === type)?.value ?? 0);
  return { y: get("year"), mo: get("month"), d: get("day"), h: get("hour"), mi: get("minute"), s: get("second") };
}

function offsetMs(date: Date, tz: string) {
  const p = zoneParts(date, tz);
  return Date.UTC(p.y, p.mo - 1, p.d, p.h, p.mi, p.s) - Math.floor(date.getTime() / 1000) * 1000;
}

const pad = (n: number) => String(n).padStart(2, "0");

/** "2026-11-20" + "14:30" typed in `tz` -> the exact UTC instant, as an ISO string. */
export function zonedToIso(date: string, time: string, tz: string) {
  const [y, m, d] = date.split("-").map(Number);
  const [hh, mm] = time.split(":").map(Number);
  const wall = Date.UTC(y, m - 1, d, hh, mm);
  const first = offsetMs(new Date(wall), tz);
  let ts = wall - first;
  const second = offsetMs(new Date(ts), tz);
  if (second !== first) ts = wall - second;
  return new Date(ts).toISOString();
}

/** An instant -> the wall-clock date and time in `tz`, for filling form inputs. */
export function isoToZoned(iso: string, tz: string) {
  const p = zoneParts(new Date(iso), tz);
  return { date: `${p.y}-${pad(p.mo)}-${pad(p.d)}`, time: `${pad(p.h)}:${pad(p.mi)}` };
}
