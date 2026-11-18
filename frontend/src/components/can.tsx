"use client";

import { useCan } from "@/lib/use-can";

/** Shows its children only when the signed-in user holds the permission code. The server still enforces it. */
export function Can({ code, children }: { code: string; children: React.ReactNode }) {
  const { can } = useCan();
  return can(code) ? <>{children}</> : null;
}
