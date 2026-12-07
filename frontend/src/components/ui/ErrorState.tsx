import { AlertTriangle, RefreshCw } from "lucide-react";
import { Button } from "./Button";

interface ErrorStateProps {
  title?: string;
  message?: string;
  description?: string;
  onRetry?: () => void;
}

export function ErrorState({
  title = "Unable to load data",
  message,
  description,
  onRetry,
}: ErrorStateProps) {
  const detail = description ?? message ?? "Please try again.";
  return (
    <div className="flex flex-col items-start justify-between gap-4 rounded-xl border border-rose-200 bg-rose-50/70 p-4 sm:flex-row sm:items-center">
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-700" />
        <div>
          <p className="text-sm font-semibold text-rose-900">{title}</p>
          <p className="mt-0.5 text-sm text-rose-800/90">{detail}</p>
        </div>
      </div>
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry}>
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </Button>
      )}
    </div>
  );
}
