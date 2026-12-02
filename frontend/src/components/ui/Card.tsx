import type { ReactNode } from "react";

type Props = {
  title?: string;
  /** Optional button or link shown on the right of the title. */
  action?: ReactNode;
  className?: string;
  children: ReactNode;
};

/** White box with a border. Most screens are made of cards. */
export default function Card({ title, action, className = "", children }: Props) {
  return (
    <section className={`rounded-xl border border-line bg-surface p-5 ${className}`}>
      {(title || action) && (
        <div className="mb-4 flex items-center justify-between gap-3">
          {title && <h2 className="font-semibold">{title}</h2>}
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

/** Small summary card with a label and a big number, as on the Dashboard. */
export function StatCard({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <section className="rounded-xl border border-line bg-surface p-5">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-2 text-2xl font-semibold">{value}</p>
      {hint && <p className="mt-1 text-xs text-muted">{hint}</p>}
    </section>
  );
}
