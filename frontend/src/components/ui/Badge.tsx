import type { ReactNode } from "react";

export type Tone = "green" | "red" | "grey" | "blue" | "amber";

const TONES: Record<Tone, string> = {
  green: "bg-brand-soft text-success",
  red: "bg-red-50 text-danger",
  grey: "bg-canvas text-muted",
  blue: "bg-blue-50 text-blue-700",
  amber: "bg-amber-50 text-amber-700",
};

/** Small rounded label for a status, a type or a tag. */
export default function Badge({ tone = "grey", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${TONES[tone]}`}>
      {children}
    </span>
  );
}
