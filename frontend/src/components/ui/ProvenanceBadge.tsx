import { CheckCircle2, Globe2, HelpCircle, MinusCircle } from "lucide-react";
import type { ProvenanceLevel } from "../../types";

interface ProvenanceBadgeProps {
  status: ProvenanceLevel;
  prefix?: string;
}

const STATUS_MAP: Record<
  ProvenanceLevel,
  { label: string; classes: string; Icon: typeof CheckCircle2 }
> = {
  verified: {
    label: "Verified",
    classes: "bg-emerald-50 text-emerald-700 border-emerald-200",
    Icon: CheckCircle2,
  },
  publicly_listed: {
    label: "Publicly listed",
    classes: "bg-forest-50 text-forest-700 border-forest-200",
    Icon: Globe2,
  },
  unverified: {
    label: "Unverified",
    classes: "bg-amber-50 text-amber-700 border-amber-200",
    Icon: HelpCircle,
  },
  missing: {
    label: "Not listed",
    classes: "bg-ivory-200 text-charcoal-600 border-border-subtle",
    Icon: MinusCircle,
  },
};

export function ProvenanceBadge({ status, prefix }: ProvenanceBadgeProps) {
  const { label, classes, Icon } = STATUS_MAP[status] ?? STATUS_MAP.unverified;

  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${classes}`}
    >
      <Icon className="h-3 w-3 shrink-0" />
      <span>{prefix ? `${prefix}: ${label}` : label}</span>
    </span>
  );
}
