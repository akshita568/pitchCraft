import type { ReactNode } from "react";

type BadgeVariant = "neutral" | "forest" | "amber" | "rose" | "outline";

interface BadgeProps {
  children: ReactNode;
  variant?: BadgeVariant;
  className?: string;
}

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  neutral: "bg-ivory-200/80 text-charcoal-700 border-border-subtle",
  forest: "bg-forest-50 text-forest-700 border-forest-200",
  amber: "bg-amber-50 text-amber-800 border-amber-200",
  rose: "bg-rose-50 text-rose-800 border-rose-200",
  outline: "bg-white text-charcoal-600 border-border-strong",
};

export function Badge({ children, variant = "neutral", className = "" }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium leading-5 ${VARIANT_CLASSES[variant]} ${className}`}
    >
      {children}
    </span>
  );
}
