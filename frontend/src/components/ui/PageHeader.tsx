import type { ReactNode } from "react";

/** Short description and the main buttons at the top of a screen. */
export default function PageHeader({ description, actions }: { description: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
      <p className="text-sm text-muted">{description}</p>
      {actions && <div className="flex gap-2">{actions}</div>}
    </div>
  );
}
