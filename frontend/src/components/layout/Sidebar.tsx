import { NavLink } from "react-router-dom";
import { NAV_GROUPS } from "../../lib/navigation";

/** Dark sidebar with Build, Test, Observe and Account groups, as in Figma. */
export default function Sidebar() {
  return (
    <aside className="flex w-64 shrink-0 flex-col bg-sidebar text-white">
      <div className="flex h-16 items-center gap-2 px-5">
        <div className="grid h-8 w-8 place-items-center rounded-lg bg-brand text-sm font-bold text-white">
          AF
        </div>
        <span className="text-lg font-semibold">AgentFlow</span>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4">
        {NAV_GROUPS.map((group) => (
          <div key={group.title} className="mb-5">
            <p className="mb-2 px-3 text-xs font-medium uppercase tracking-wide text-sidebar-text">
              {group.title}
            </p>
            {group.items.map(({ label, path, icon: Icon }) => (
              <NavLink
                key={path}
                to={path}
                end={path === "/"}
                className={({ isActive }) =>
                  `mb-1 flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
                    isActive
                      ? "bg-brand font-medium text-white"
                      : "text-sidebar-text hover:bg-sidebar-hover hover:text-white"
                  }`
                }
              >
                <Icon size={18} />
                {label}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
    </aside>
  );
}
