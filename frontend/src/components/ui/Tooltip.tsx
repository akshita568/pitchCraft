import { useId, useState } from "react";
import { HelpCircle } from "lucide-react";

interface TooltipProps {
  label: string;
  children?: React.ReactNode;
}

export function Tooltip({ label, children }: TooltipProps) {
  const [open, setOpen] = useState(false);
  const tooltipId = useId();

  return (
    <span
      className="relative inline-flex items-center"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      <button
        type="button"
        aria-describedby={open ? tooltipId : undefined}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onClick={() => setOpen((prev) => !prev)}
        className="inline-flex items-center text-charcoal-400 transition hover:text-charcoal-700 focus:outline-none focus:ring-2 focus:ring-forest-500/30 rounded-full"
      >
        {children ?? <HelpCircle className="h-3.5 w-3.5" />}
      </button>
      {open && (
        <span
          id={tooltipId}
          role="tooltip"
          className="absolute bottom-full left-1/2 z-40 mb-2 w-60 -translate-x-1/2 rounded-lg border border-border-subtle bg-charcoal-900 px-3 py-2 text-left text-xs font-normal leading-relaxed text-white shadow-elevated"
        >
          {label}
        </span>
      )}
    </span>
  );
}
