import { TimeOffReviewPage } from "@/components/time-off/review-page";

export default async function HRTimeOffPage({ searchParams }: { searchParams: Promise<{ view?: string }> }) {
  const view = (await searchParams).view === "reviewed" ? "reviewed" : "pending";
  return <TimeOffReviewPage key={view} scope="hr" initialView={view} />;
}
