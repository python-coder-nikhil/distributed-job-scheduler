import { Bell, LogOut, Menu, Moon, Search, Sun, User } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";
import { useAuthStore } from "@/stores/auth";
import { useThemeStore } from "@/stores/theme";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Breadcrumbs } from "./Breadcrumbs";

interface TopbarProps {
  onMenuClick: () => void;
}

export function Topbar({ onMenuClick }: TopbarProps) {
  const { dark, toggle } = useThemeStore();
  const { user, logout } = useAuthStore();
  const navigate = useNavigate();
  const location = useLocation();

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  return (
    <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-[var(--border)] bg-[var(--bg-elevated)]/80 px-4 backdrop-blur">
      <button
        onClick={onMenuClick}
        className="rounded-lg p-2 text-[var(--text-muted)] hover:bg-[var(--bg-subtle)] lg:hidden"
      >
        <Menu className="size-5" />
      </button>

      <Breadcrumbs pathname={location.pathname} />

      <div className="ml-auto flex items-center gap-1.5">
        <div className="relative hidden md:block">
          <Search className="absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
          <input
            placeholder="Search jobs, executions…"
            className="h-8 w-56 rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] pl-8 pr-3 text-xs text-[var(--text)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-2 focus:ring-[var(--primary)]/40"
            onKeyDown={(e) => {
              if (e.key === "Enter") navigate(`/jobs?q=${encodeURIComponent((e.target as HTMLInputElement).value)}`);
            }}
          />
        </div>

        <button
          onClick={toggle}
          className="rounded-lg p-2 text-[var(--text-muted)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text)]"
          aria-label="Toggle theme"
        >
          {dark ? <Sun className="size-4" /> : <Moon className="size-4" />}
        </button>

        <button className="relative rounded-lg p-2 text-[var(--text-muted)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text)]">
          <Bell className="size-4" />
          <span className="absolute right-1.5 top-1.5 size-1.5 rounded-full bg-[var(--danger)]" />
        </button>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button className="ml-1 flex items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-[var(--bg-subtle)]">
              <div className="flex size-7 items-center justify-center rounded-full bg-[var(--primary)]/15 text-[var(--primary)]">
                <User className="size-3.5" />
              </div>
              <div className="hidden text-left sm:block">
                <p className="text-xs font-medium leading-tight text-[var(--text)]">
                  {user?.full_name || user?.email || "Account"}
                </p>
                <p className="text-[10px] capitalize leading-tight text-[var(--text-muted)]">{user?.role}</p>
              </div>
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-48">
            <DropdownMenuLabel>My Account</DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={() => navigate("/settings")}>Settings</DropdownMenuItem>
            <DropdownMenuItem onClick={handleLogout} className="text-[var(--danger)]">
              <LogOut className="mr-2 size-3.5" /> Log out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
