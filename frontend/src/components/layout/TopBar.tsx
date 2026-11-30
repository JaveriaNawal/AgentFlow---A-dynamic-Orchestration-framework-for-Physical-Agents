import { useLocation, useNavigate } from "react-router-dom";
import { LogOut, Search } from "lucide-react";
import { NAV_ITEMS } from "../../lib/navigation";

export default function TopBar() {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const title = NAV_ITEMS.find((i) => i.path === pathname)?.label ?? "AgentFlow";

  return (
    <header className="flex h-16 items-center justify-between border-b border-line bg-surface px-6">
      <h1 className="text-lg font-semibold">{title}</h1>
      <div className="flex items-center gap-3">
        <div className="flex items-center gap-2 rounded-lg border border-line px-3 py-1.5 text-sm text-muted">
          <Search size={16} />
          <input className="w-48 bg-transparent outline-none" placeholder="Search" />
        </div>
        <button
          onClick={() => navigate("/login")}
          className="flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm text-muted hover:bg-canvas hover:text-ink"
        >
          <LogOut size={16} /> Log out
        </button>
      </div>
    </header>
  );
}
