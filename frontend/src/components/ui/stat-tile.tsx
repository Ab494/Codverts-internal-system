import Link from "next/link";
import { ArrowRight, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/cn";

/** The one palette for coloured summary tiles. Change a colour here and every page follows. */
export const TILE_COLORS = {
  teal: "#17a2b8",
  green: "#28a745",
  orange: "#fd7e14",
  pink: "#e83e8c",
  blue: "#007bff",
  purple: "#6f42c1",
  red: "#dc3545",
  navy: "#1f3b5c",
} as const;

export type TileColor = keyof typeof TILE_COLORS;

export function StatTile({
  icon: Icon,
  label,
  value,
  hint,
  color = "teal",
  href,
  onClick,
  compact = false,
  progress,
}: {
  icon: LucideIcon;
  label: string;
  value: React.ReactNode;
  hint?: string;
  color?: TileColor;
  href?: string;
  onClick?: () => void;
  compact?: boolean;
  progress?: number;
}) {
  const interactive = !!(href || onClick);
  const body = (
    <>
      <div className="relative min-w-0 flex-1 p-4 text-left">
        <Icon className="absolute right-3 top-3 h-12 w-12 opacity-20" aria-hidden="true" />
        <div className={cn("font-bold leading-tight", compact ? "break-words pr-10 text-[20px]" : "text-[28px]")}>
          {value}
        </div>
        <div className="mt-1 text-[14px]">{label}</div>
        {hint && <div className="text-[13px] opacity-90">{hint}</div>}
        {progress !== undefined && (
          <div className="mt-2 h-1 w-full overflow-hidden rounded-full bg-black/20">
            <div className="h-full rounded-full bg-white" style={{ width: `${Math.min(Math.max(progress, 0), 100)}%` }} />
          </div>
        )}
      </div>
      <div className="flex items-center justify-center gap-1 bg-black/10 py-1.5 text-[13px]">
        {interactive ? (
          <>
            More info <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </>
        ) : (
          <>&nbsp;</>
        )}
      </div>
    </>
  );
  const cls = cn(
    "flex h-full w-full flex-col overflow-hidden rounded-card text-white shadow-sm",
    interactive && "transition hover:brightness-95",
  );
  const style = { backgroundColor: TILE_COLORS[color] };
  if (href) {
    return (
      <Link href={href} className={cls} style={style}>
        {body}
      </Link>
    );
  }
  if (onClick) {
    return (
      <button type="button" onClick={onClick} className={cls} style={style}>
        {body}
      </button>
    );
  }
  return (
    <div className={cls} style={style}>
      {body}
    </div>
  );
}
