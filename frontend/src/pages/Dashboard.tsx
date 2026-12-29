import { useQuery } from "@tanstack/react-query";
import { Activity, CheckCircle2, Clock, Server, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import type { Page } from "@/types";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";

interface HealthResponse {
  status: string;
  version: string;
}

function StatCard({
  title,
  value,
  icon: Icon,
  hint,
}: {
  title: string;
  value: string | number;
  icon: React.ElementType;
  hint?: string;
}) {
  return (
    <Card>
      <CardContent className="flex items-center gap-4 pt-5">
        <div className="flex size-11 items-center justify-center rounded-xl bg-[var(--primary)]/10 text-[var(--primary)]">
          <Icon className="size-5" />
        </div>
        <div className="min-w-0">
          <p className="text-2xl font-bold tracking-tight text-[var(--text)]">{value}</p>
          <p className="truncate text-xs text-[var(--text-muted)]">{title}</p>
          {hint && <p className="text-[10px] text-[var(--text-muted)]">{hint}</p>}
        </div>
      </CardContent>
    </Card>
  );
}

export function Dashboard() {
  const health = useQuery<HealthResponse>({
    queryKey: ["health"],
    queryFn: async () => (await api.get("/health")).data,
    refetchInterval: 30000,
  });

  const jobsCount = useQuery<Page<unknown>>({
    queryKey: ["jobs-count"],
    queryFn: async () => (await api.get("/jobs/", { params: { page_size: 1 } })).data,
    refetchInterval: 30000,
    retry: false,
  });
  const execCount = useQuery<Page<unknown>>({
    queryKey: ["executions-count"],
    queryFn: async () => (await api.get("/executions/", { params: { page_size: 1 } })).data,
    refetchInterval: 30000,
    retry: false,
  });

  const jobsTotal = jobsCount.data?.meta.total;
  const execTotal = execCount.data?.meta.total;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-[var(--text)]">Dashboard</h1>
          <p className="text-sm text-[var(--text-muted)]">
            Overview of your distributed job scheduling platform
          </p>
        </div>
        <Badge variant={health.data?.status === "ok" ? "success" : "warning"}>
          API {health.isLoading ? "checking…" : health.data?.status ?? "unreachable"}
        </Badge>
      </div>

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <StatCard
          title="Total Jobs"
          value={jobsTotal ?? "—"}
          icon={Activity}
          hint={jobsCount.isError ? "API error" : undefined}
        />
        <StatCard title="Active Jobs" value="—" icon={CheckCircle2} hint="Available in Phase 3" />
        <StatCard
          title="Total Executions"
          value={execTotal ?? "—"}
          icon={Clock}
          hint={execCount.isError ? "API error" : undefined}
        />
        <StatCard title="Failed (24h)" value="—" icon={XCircle} hint="Available in Phase 7" />
        <StatCard title="Active Workers" value="—" icon={Server} hint="Available in Phase 5" />
        <StatCard title="Queue Backlog" value="—" icon={Activity} hint="Available in Phase 7" />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Execution Trends</CardTitle>
              <CardDescription>Job executions over time</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <Skeleton className="h-48 w-full" />
            <p className="mt-3 text-center text-xs text-[var(--text-muted)]">
              Charts populate once the execution pipeline is live (Phase 7).
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Recent Activity</CardTitle>
              <CardDescription>Latest executions and worker events</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <div className="flex h-48 flex-col items-center justify-center gap-2 text-center">
              <Activity className="size-8 text-[var(--text-muted)]" />
              <p className="text-sm text-[var(--text-muted)]">
                No activity yet. Create your first job to get started.
              </p>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
