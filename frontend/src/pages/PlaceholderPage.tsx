import { Link } from "lucide-react";
import { Construction } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";

const PHASE_NOTES: Record<string, string> = {
  "/jobs": "Job management APIs and UI arrive in Phase 3.",
  "/jobs/new": "Job creation arrives in Phase 3.",
  "/schedules": "The scheduling engine and schedule UI arrive in Phase 4.",
  "/executions": "Execution tracking arrives in Phases 5–6.",
  "/workers": "Worker registration and heartbeats arrive in Phase 5.",
  "/queues": "RabbitMQ queue monitoring arrives in Phase 7.",
  "/analytics": "Aggregated analytics arrive in Phase 7.",
  "/logs": "Execution logs arrive in Phases 5–6.",
  "/health": "Deep health checks and Prometheus metrics arrive in Phase 7.",
  "/settings": "System settings arrive in Phase 9.",
};

export function PlaceholderPage({ path }: { path: string }) {
  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <Card className="w-full max-w-md">
        <CardContent className="flex flex-col items-center gap-4 py-12 text-center">
          <div className="rounded-full bg-[var(--primary)]/10 p-4 text-[var(--primary)]">
            <Construction className="size-8" />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-[var(--text)]">
              {path.split("/").filter(Boolean).map((s) => s[0].toUpperCase() + s.slice(1)).join(" ") || "Page"}
            </h2>
            <p className="mt-1 text-sm text-[var(--text-muted)]">
              {PHASE_NOTES[path] ?? "This module is under construction."}
            </p>
          </div>
          <Link to="/" className="text-sm text-[var(--primary)] hover:underline">
            ← Back to dashboard
          </Link>
        </CardContent>
      </Card>
    </div>
  );
}
