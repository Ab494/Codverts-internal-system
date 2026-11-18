"use client";

import { MeetingsDirectory } from "@/components/meetings/meetings-directory";

export default function UpcomingMeetingsPage() {
  return <MeetingsDirectory title="Upcoming Meetings" scope="upcoming" defaultOrdering="start_at" />;
}
