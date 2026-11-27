import { formatDate } from "@/lib/format";
import type { TimeOffDates } from "@/lib/time-off-api";

export function TimeOffDateRange({ start_date, end_date }: TimeOffDates) {
  return (
    <>
      <time dateTime={start_date}>{formatDate(start_date)}</time>
      {start_date !== end_date && <> to <time dateTime={end_date}>{formatDate(end_date)}</time></>}
    </>
  );
}
