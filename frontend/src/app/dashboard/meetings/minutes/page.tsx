"use client";

import { MeetingsDirectory } from "@/components/meetings/meetings-directory";

export default function MeetingMinutesPage() {
  return (
    <MeetingsDirectory
      title="Meeting Minutes"
      description="Completed meetings that don't have minutes yet. Open one to record them."
      needsMinutes
    />
  );
}
