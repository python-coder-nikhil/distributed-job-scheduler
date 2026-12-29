import { Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";

const LABELS: Record<string, string> = {
  "": "Dashboard",
  jobs: "Jobs",
  new: "Create Job",
  schedules: "Scheduled Jobs",
  executions: "Executions",
  workers: "Workers",
  queues: "Queues",
  analytics: "Analytics",
  logs: "Logs",
  health: "System Health",
  settings: "Settings",
  users: "Users",
};

export function Breadcrumbs({ pathname }: { pathname: string }) {
  const segments = pathname.split("/").filter(Boolean);
  return (
    <nav className="flex items-center gap-1 text-sm text-[var(--text-muted)]">
      <Link to="/" className="hover:text-[var(--text)]">
        Home
      </Link>
      {segments.map((seg, i) => {
        const to = "/" + segments.slice(0, i + 1).join("/");
        const isLast = i === segments.length - 1;
        const label = LABELS[seg] ?? (isNaN(Number(seg)) ? seg : `#${seg}`);
        return (
          <span key={to} className="flex items-center gap-1">
            <ChevronRight className="size-3.5" />
            {isLast ? (
              <span className="font-medium capitalize text-[var(--text)]">{label}</span>
            ) : (
              <Link to={to} className="hover:text-[var(--text)]">
                {label}
              </Link>
            )}
          </span>
        );
      })}
    </nav>
  );
}
