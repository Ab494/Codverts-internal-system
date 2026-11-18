"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchMe } from "@/lib/auth";

/** Reads the signed-in user's permission codes. The server enforces them; this only decides what to show. */
export function useCan() {
  const { data: me } = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const codes = new Set(me?.permissions ?? []);
  return {
    ready: !!me,
    can: (code: string) => !!me && (me.is_superuser || codes.has(code)),
  };
}
