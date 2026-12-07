import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";

export type ToastTone = "success" | "error" | "info" | "warning";

export interface ToastMessage {
  id: string;
  tone: ToastTone;
  title: string;
  description?: string;
}

interface ToastViewportProps {
  toasts: ToastMessage[];
  onDismiss: (id: string) => void;
}

const TONE_STYLES: Record<ToastTone, string> = {
  success: "border-emerald-200 bg-white text-charcoal-900",
  error: "border-rose-200 bg-white text-charcoal-900",
  info: "border-border-subtle bg-white text-charcoal-900",
  warning: "border-amber-200 bg-white text-charcoal-900",
};

function ToastIcon({ tone }: { tone: ToastTone }) {
  switch (tone) {
    case "success":
      return <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />;
    case "error":
      return <XCircle className="h-4 w-4 shrink-0 text-rose-600" />;
    case "warning":
      return <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />;
    case "info":
    default:
      return <Info className="h-4 w-4 shrink-0 text-forest-700" />;
  }
}

export function ToastViewport({ toasts, onDismiss }: ToastViewportProps) {
  if (toasts.length === 0) return null;

  return (
    <div
      aria-live="polite"
      className="pointer-events-none fixed bottom-5 right-5 z-50 flex w-full max-w-sm flex-col gap-2 px-4 sm:px-0"
    >
      {toasts.map((toast) => (
        <div
          key={toast.id}
          role="status"
          className={`pointer-events-auto flex items-start gap-3 rounded-xl border p-3.5 shadow-elevated ${TONE_STYLES[toast.tone]}`}
        >
          <ToastIcon tone={toast.tone} />
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium text-charcoal-900">{toast.title}</p>
            {toast.description && (
              <p className="mt-0.5 text-xs leading-relaxed text-charcoal-500">
                {toast.description}
              </p>
            )}
          </div>
          <button
            type="button"
            aria-label="Dismiss notification"
            onClick={() => onDismiss(toast.id)}
            className="rounded-md p-1 text-charcoal-400 transition hover:bg-ivory-100 hover:text-charcoal-700"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      ))}
    </div>
  );
}
