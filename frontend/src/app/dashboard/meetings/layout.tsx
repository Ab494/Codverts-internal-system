"use client";

import { ToastProvider } from "@/components/ui/toast";

export default function MeetingsLayout({ children }: { children: React.ReactNode }) {
  return <ToastProvider>{children}</ToastProvider>;
}
