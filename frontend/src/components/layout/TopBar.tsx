import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { Bell, BookOpen } from "lucide-react";
import { NAV_ITEMS } from "../../lib/navigation";
import { apiGet, type Health } from "../../lib/api";

/* Top bar as in Figma: page path on the left, orchestrator status and links on the right. */
export default function TopBar() {
  const { pathname } = useLocation();
  const title = NAV_ITEMS.find((i) => i.path === pathname)?.label ?? "AgentFlow";
  const [online, setOnline] = useState<boolean | null>(null);

  // The status label reads the real backend health check.
  useEffect(() => {
    apiGet<Health>("/health")
      .then((h) => setOnline(h.status === "ok"))
      .catch(() => setOnline(false));
  }, []);

  return (
    <header className="flex h-14 items-center justify-between border-b border-line bg-surface px-6">
      <div className="flex items-center gap-3 text-sm">
        <span className="text-muted">AgentFlow</span>
        <span className="text-muted">/</span>
        <span className="font-medium">{title}</span>
        <span
          className={`ml-2 flex items-center gap-1.5 rounded-md border px-2 py-0.5 font-mono text-xs ${
            online ? "border-brand/30 bg-brand-soft text-success" : "border-line bg-canvas text-muted"
          }`}
        >
          <span className={`h-1.5 w-1.5 rounded-full ${online ? "bg-brand" : "bg-muted"}`} />
          Orchestrator: {online === null ? "checking" : online ? "Online" : "Offline"}
        </span>
      </div>
      <div className="flex items-center gap-1 text-sm text-muted">
        <a href="#" className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 hover:bg-canvas hover:text-ink">
          <BookOpen size={16} /> Docs
        </a>
        <button className="rounded-lg p-2 hover:bg-canvas hover:text-ink" aria-label="Notifications">
          <Bell size={16} />
        </button>
      </div>
    </header>
  );
}
