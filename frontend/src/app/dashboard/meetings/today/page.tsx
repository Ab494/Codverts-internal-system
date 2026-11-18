"use client";

import { MeetingsDirectory } from "@/components/meetings/meetings-directory";

export default function TodaysMeetingsPage() {
  return <MeetingsDirectory title="Today's Meetings" scope="today" defaultOrdering="start_at" />;
}
