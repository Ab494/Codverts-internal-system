import { Button } from "./button";

export function Pagination({
  page,
  count,
  hasNext,
  hasPrevious,
  noun = "items",
  summary,
  onPageChange,
}: {
  page: number;
  count: number;
  hasNext: boolean;
  hasPrevious: boolean;
  noun?: string;
  summary?: React.ReactNode;
  onPageChange: (page: number) => void;
}) {
  return (
    <div className="mt-4 flex items-center justify-between text-sm text-muted">
      {summary ?? <span>
        {count} {noun}, page {page}
      </span>}
      <div className="flex gap-2">
        <Button variant="secondary" size="sm" disabled={!hasPrevious} onClick={() => onPageChange(page - 1)}>
          Previous
        </Button>
        <Button variant="secondary" size="sm" disabled={!hasNext} onClick={() => onPageChange(page + 1)}>
          Next
        </Button>
      </div>
    </div>
  );
}
