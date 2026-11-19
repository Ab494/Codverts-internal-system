"use client";

import { MeetingsDashboard } from "@/components/meetings/meetings-dashboard";
import { MeetingsDirectory } from "@/components/meetings/meetings-directory";

export default function MeetingsPage() {
  return (
    <MeetingsDirectory
      title="Meetings"
      description="Schedule, run and follow up on internal and client meetings."
      top={<MeetingsDashboard />}
      allowCreate
    />
  );
}
