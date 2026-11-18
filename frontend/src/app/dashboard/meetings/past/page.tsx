"use client";

import { MeetingsDirectory } from "@/components/meetings/meetings-directory";

export default function PastMeetingsPage() {
  return <MeetingsDirectory title="Past Meetings" scope="past" defaultOrdering="-start_at" />;
}
