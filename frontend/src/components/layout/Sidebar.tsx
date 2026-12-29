import {
  Activity,
  BarChart3,
  CalendarClock,
  ChevronLeft,
  ClipboardList,
  Cpu,
  FileText,
  Gauge,
  LayoutDashboard,
  ListChecks,
  PlusCircle,
  ScrollText,
  Settings,
  Layers,
  Users,
} from "lucide-react";
import { NavLink } from "react-router-dom";
import { cn } from "@/lib/utils";
import { useAuthStore } from "@/stores/auth";

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/jobs", label: "All Jobs", icon: ListChecks },
  { to: "/jobs/new", label: "Create Job", icon: PlusCircle },
  { to: "/schedules", label: "Scheduled Jobs", icon: CalendarClock },
  { to: "/executions", label: "Executions", icon: Activity },
  { to: "/workers", label: "Workers", icon: Cpu },
  { to: "/queues", label: "Queues", icon: Layers },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/logs", label: "Logs", icon: ScrollText },
  { to: "/health", label: "System Health", icon: Gauge },
  { to: "/settings", label: "Settings", icon: Settings },
];

interface SidebarProps {
  collapsed: boolean;
  onToggle: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function Sidebar({ collapsed, onToggle, mobileOpen, onCloseMobile }: SidebarProps) {
  const role = useAuthStore((s) => s.user?.role);
  const nav = role === "admin" ? [...NAV.slice(0, -1), { to: "/users", label: "Users", icon: Users }, NAV[NAV.length - 1]] : NAV;
  return (
    <>
      {/* Mobile overlay */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/50 lg:hidden"
          onClick={onCloseMobile}
        />
      )}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex flex-col border-r border-[var(--border)] bg-[var(--bg-elevated)] transition-all duration-200",
          collapsed ? "w-16" : "w-60",
          mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0",
        )}
      >
        <div className="flex h-14 items-center gap-2 border-b border-[var(--border)] px-4">
          <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-[var(--primary)] text-white">
            <ClipboardList className="size-4" />
          </div>
          {!collapsed && (
            <span className="truncate text-sm font-bold tracking-tight text-[var(--text)]">
              Job Scheduler
            </span>
          )}
        </div>

        <nav className="flex-1 overflow-y-auto px-2 py-3">
          <ul className="space-y-0.5">
            {nav.map(({ to, label, icon: Icon, end }) => (
              <li key={to}>
                <NavLink
                  to={to}
                  end={end}
                  onClick={onCloseMobile}
                  className={({ isActive }) =>
                    cn(
                      "group flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                      isActive
                        ? "bg-[var(--primary)]/10 text-[var(--primary)]"
                        : "text-[var(--text-muted)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text)]",
                      collapsed && "justify-center px-0",
                    )
                  }
                >
                  <Icon className="size-4 shrink-0" />
                  {!collapsed && <span className="truncate">{label}</span>}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>

        <div className="border-t border-[var(--border)] p-2">
          <a
            href="/api/docs"
            target="_blank"
            rel="noreferrer"
            className={cn(
              "flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-[var(--text-muted)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text)]",
              collapsed && "justify-center px-0",
            )}
          >
            <FileText className="size-4 shrink-0" />
            {!collapsed && <span>API Docs</span>}
          </a>
          <button
            onClick={onToggle}
            className={cn(
              "mt-1 flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm text-[var(--text-muted)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text)]",
              collapsed && "justify-center px-0",
            )}
          >
            <ChevronLeft className={cn("size-4 shrink-0 transition-transform", collapsed && "rotate-180")} />
            {!collapsed && <span>Collapse</span>}
          </button>
        </div>
      </aside>
    </>
  );
}
