import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Loader2 } from "lucide-react";

type ButtonVariant = "primary" | "secondary" | "outline" | "ghost" | "danger";
type ButtonSize = "sm" | "md" | "lg";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  children: ReactNode;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-forest-700 text-white border border-forest-800 hover:bg-forest-800 shadow-card disabled:bg-forest-700/60",
  secondary:
    "bg-forest-50 text-forest-800 border border-forest-200 hover:bg-forest-100 disabled:opacity-60",
  outline:
    "bg-white text-charcoal-800 border border-border-strong hover:bg-ivory-100 shadow-card disabled:opacity-60",
  ghost:
    "bg-transparent text-charcoal-600 border border-transparent hover:bg-ivory-200/70 hover:text-charcoal-900",
  danger:
    "bg-rose-600 text-white border border-rose-700 hover:bg-rose-700 shadow-card disabled:opacity-60",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "h-8 px-3 text-xs gap-1.5",
  md: "h-9 px-3.5 text-sm gap-2",
  lg: "h-11 px-5 text-sm gap-2",
};

export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  disabled,
  className = "",
  children,
  type = "button",
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`inline-flex whitespace-nowrap items-center justify-center rounded-lg font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-forest-500/30 disabled:cursor-not-allowed ${VARIANT_CLASSES[variant]} ${SIZE_CLASSES[size]} ${className}`}
      {...rest}
    >
      {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
      {children}
    </button>
  );
}
