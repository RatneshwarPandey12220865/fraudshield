import { Activity, Bell, Brain, FlaskConical, FolderSearch, LayoutDashboard, LogOut, ShieldCheck, Users } from "lucide-react";
import { NavLink, Navigate, Outlet } from "react-router-dom";
import { Spinner } from "../components/Feedback";
import { useAuth } from "../context/AuthContext";
import { cn, titleCase } from "../lib/utils";

const nav = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/live", label: "Live monitor", icon: Activity },
  { to: "/alerts", label: "Alerts", icon: Bell },
  { to: "/cases", label: "Cases", icon: FolderSearch },
  { to: "/score", label: "Score tester", icon: FlaskConical, roles: ["admin", "analyst"] },
  { to: "/models", label: "Model monitoring", icon: Brain },
  { to: "/team", label: "Team", icon: Users, roles: ["admin"] },
];

export function AppLayout() {
  const { user, loading, logout } = useAuth();
  if (loading) return <Spinner />;
  if (!user) return <Navigate to="/login" replace />;

  return (
    <div className="flex min-h-screen">
      <aside className="hidden w-60 shrink-0 flex-col bg-slate-900 text-slate-300 md:flex">
        <div className="flex items-center gap-2 px-5 py-5 text-white">
          <div className="rounded-lg bg-brand-600 p-1.5">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <span className="text-lg font-semibold">FraudShield</span>
        </div>
        <nav className="flex flex-1 flex-col gap-1 px-3">
          {nav
            .filter((item) => !item.roles || item.roles.includes(user.role))
            .map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  cn("flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium hover:bg-slate-800 hover:text-white", isActive && "bg-slate-800 text-white")
                }
              >
                <Icon className="h-4 w-4" /> {label}
              </NavLink>
            ))}
        </nav>
        <div className="border-t border-slate-800 p-4">
          <p className="truncate text-sm font-medium text-white">{user.full_name}</p>
          <p className="truncate text-xs">{titleCase(user.role)}</p>
          <button onClick={logout} className="mt-3 flex items-center gap-2 text-sm hover:text-white">
            <LogOut className="h-4 w-4" /> Sign out
          </button>
        </div>
      </aside>
      <main className="flex-1 overflow-x-hidden p-6 lg:p-8">
        {user.role === "viewer" && (
          <div className="mb-4 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
            You have read-only access. Ask an admin to make you an analyst to work cases.
          </div>
        )}
        <Outlet />
      </main>
    </div>
  );
}
