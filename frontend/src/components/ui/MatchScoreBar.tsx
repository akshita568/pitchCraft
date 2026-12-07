interface MatchScoreBarProps {
  score: number;
  label?: string;
  compact?: boolean;
}

export function MatchScoreBar({ score, label, compact = false }: MatchScoreBarProps) {
  const clamped = Math.max(0, Math.min(100, Math.round(score)));

  const colorClass =
    clamped >= 75
      ? "bg-forest-600"
      : clamped >= 50
      ? "bg-emerald-500"
      : "bg-charcoal-400";

  const pillClass =
    clamped >= 75
      ? "bg-forest-50 text-forest-700 border-forest-100"
      : clamped >= 50
      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
      : "bg-ivory-200 text-charcoal-700 border-border-subtle";

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-2 text-xs">
        {label && <span className="font-medium text-charcoal-700">{label}</span>}
        <span
          className={`inline-flex items-center rounded-full border px-2 py-0.5 font-semibold tabular-nums ${pillClass}`}
        >
          {clamped}% match
        </span>
      </div>
      {!compact && (
        <div className="h-1.5 w-full overflow-hidden rounded-full bg-ivory-200">
          <div
            className={`h-full rounded-full transition-all duration-300 ${colorClass}`}
            style={{ width: `${clamped}%` }}
          />
        </div>
      )}
    </div>
  );
}
