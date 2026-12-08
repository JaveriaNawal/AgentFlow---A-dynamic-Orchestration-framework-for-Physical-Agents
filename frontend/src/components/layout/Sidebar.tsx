import { Link, NavLink, useNavigate } from "react-router-dom";
import { LogOut, Network, Search, Settings } from "lucide-react";
import { NAV_GROUPS } from "../../lib/navigation";
import { clearLogin, currentUser } from "../../lib/api";

/*
  Dark sidebar as in the Figma Dashboard frame:
  logo and version, search box, the Build, Test and Observe groups,
  and the user card at the bottom.
*/
export default function Sidebar() {
  const navigate = useNavigate();
  const user = currentUser();
  const initials = user
    ? user.full_name.split(" ").map((w) => w[0]).slice(0, 2).join("").toUpperCase()
    : "?";

  function logout() {
    clearLogin();
    navigate("/login");
  }

  return (
    <aside className="flex w-64 shrink-0 flex-col bg-sidebar text-white">
      {/* Logo. To use the exported Figma logo, put logo.svg in frontend/public
          and replace the green box with: <img src="/logo.svg" alt="" className="h-9 w-9" /> */}
      <div className="flex items-center gap-3 px-5 pt-5 pb-4">
        <div className="grid h-9 w-9 place-items-center rounded-lg bg-brand">
          <Network size={20} />
        </div>
        <div className="leading-tight">
          <p className="font-semibold">AgentFlow</p>
          <p className="font-mono text-[11px] tracking-wide text-sidebar-text">V0.1 CORE</p>
        </div>
      </div>

      <div className="px-3 pb-2">
        <div className="flex items-center gap-2 rounded-lg bg-sidebar-hover px-3 py-2 text-sm text-sidebar-text">
          <Search size={15} />
          <input className="min-w-0 flex-1 bg-transparent text-white outline-none placeholder:text-sidebar-text" placeholder="Search framework..." />
          <span className="font-mono text-[10px]">Ctrl K</span>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-3">
        {NAV_GROUPS.filter((g) => !g.hidden).map((group) => (
          <div key={group.title} className="mb-4">
            <p className="mb-1.5 px-3 text-[11px] font-medium uppercase tracking-wider text-sidebar-text">
              {group.title}
            </p>
            {group.items.map(({ label, path, icon: Icon }) => (
              <NavLink
                key={path}
                to={path}
                end={path === "/"}
                className={({ isActive }) =>
                  `mb-0.5 flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
                    isActive
                      ? "bg-brand font-medium text-white"
                      : "text-sidebar-text hover:bg-sidebar-hover hover:text-white"
                  }`
                }
              >
                <Icon size={17} />
                {label}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>

      {/* User card: the signed in user from the login token. */}
      <div className="flex items-center gap-3 border-t border-white/10 px-4 py-3">
        <div className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-brand text-sm font-semibold">
          {initials}
        </div>
        <div className="min-w-0 flex-1 leading-tight">
          <p className="truncate text-sm font-medium">{user ? user.full_name : "Not signed in"}</p>
          <p className="truncate text-xs capitalize text-sidebar-text">{user ? user.role : "guest"}</p>
        </div>
        <Link to="/profile" className="rounded-md p-1 text-sidebar-text hover:text-white" aria-label="Profile and settings">
          <Settings size={17} />
        </Link>
        <button onClick={logout} className="rounded-md p-1 text-sidebar-text hover:text-white" aria-label={user ? "Log out" : "Sign in"}>
          <LogOut size={17} />
        </button>
      </div>
    </aside>
  );
}
