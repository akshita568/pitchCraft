import type { ReactNode } from "react";

interface PageHeaderProps {
  title: string;
  description?: string;
  subtitle?: string;
  actions?: ReactNode;
}

export function PageHeader({ title, description, subtitle, actions }: PageHeaderProps) {
  const helper = subtitle ?? description;
  return (
    <div className="flex flex-col gap-4 border-b border-border-subtle pb-5 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-charcoal-900 sm:text-2xl">{title}</h1>
        {helper && <p className="mt-1 text-sm text-charcoal-500">{helper}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5">{actions}</div>}
    </div>
  );
}
