import type { ReactNode } from "react";
import { X } from "lucide-react";

type Props = {
  title: string;
  open: boolean;
  onClose: () => void;
  children: ReactNode;
};

/** The Inspector panel on the right side of a screen, as in Figma. */
export default function Panel({ title, open, onClose, children }: Props) {
  if (!open) return null;

  return (
    <aside className="w-full shrink-0 rounded-xl border border-line bg-surface lg:w-96">
      <div className="flex items-center justify-between border-b border-line px-5 py-4">
        <h2 className="font-semibold">{title}</h2>
        <button onClick={onClose} className="rounded-lg p-1 text-muted hover:bg-canvas hover:text-ink" aria-label="Close">
          <X size={18} />
        </button>
      </div>
      <div className="space-y-4 p-5">{children}</div>
    </aside>
  );
}
