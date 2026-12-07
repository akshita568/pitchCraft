import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: string;
  action?: ReactNode;
}

export function EmptyState({ icon: Icon, title, description, action }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border-strong bg-ivory-50 px-6 py-12 text-center">
      <div className="flex h-11 w-11 items-center justify-center rounded-lg border border-border-subtle bg-white text-forest-700 shadow-card">
        <Icon className="h-5 w-5" />
      </div>
      <h3 className="mt-4 text-sm font-semibold text-charcoal-900">{title}</h3>
      <p className="mt-1.5 max-w-md text-sm text-charcoal-500">{description}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}
