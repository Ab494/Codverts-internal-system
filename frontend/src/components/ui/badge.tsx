import { cn } from "@/lib/cn";

type Tone = "neutral" | "brand" | "success" | "warning" | "danger" | "info";

const SOFT: Record<Tone, string> = {
  neutral: "bg-gray-100 text-gray-700",
  brand: "bg-brand-50 text-brand-700",
  success: "bg-green-100 text-green-700",
  warning: "bg-amber-100 text-amber-800",
  danger: "bg-red-100 text-red-700",
  info: "bg-blue-100 text-blue-700",
};

const SOLID: Record<Tone, string> = {
  neutral: "bg-gray-500 text-white",
  brand: "bg-brand-600 text-white",
  success: "bg-success text-white",
  warning: "bg-amber-500 text-white",
  danger: "bg-danger text-white",
  info: "bg-info text-white",
};

export function Badge({
  tone = "neutral",
  solid = false,
  className,
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & { tone?: Tone; solid?: boolean }) {
  return (
    <span
      className={cn(
        "inline-flex items-center px-2.5 py-0.5 text-xs font-medium",
        solid ? "rounded" : "rounded-full",
        solid ? SOLID[tone] : SOFT[tone],
        className,
      )}
      {...props}
    />
  );
}
