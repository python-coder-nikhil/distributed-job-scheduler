import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity, CheckCircle2, Clock, Server, XCircle, ListChecks,
} from "lucide-react";
import {
  Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { api, apiErrorMessage } from "@/lib/api";
import type { PlatformSummary } from "@/types";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { TableSkeleton } from "@/components/ui/skeleton";
import { formatDistanceToNow } from "date-fns";

function StatCard({
  title, value, icon: Icon, hint,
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
  const summary = useQuery<PlatformSummary>({
    queryKey: ["summary"],
    queryFn: async () => (await api.get("/summary")).data,
    refetchInterval: 15000,
    retry: false,
  });

  const health = useQuery<{ status: string; version: string }>({
    queryKey: ["health"],
    queryFn: async () => (await api.get("/health")).data,
    refetchInterval: 30000,
    retry: false,
  });

  const s = summary.data;
  const chartData = (s?.hourly ?? []).map((h) => ({
    ...h,
    label: new Date(h.hour).toLocaleTimeString([], { hour: "2-digit" }),
  }));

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

      {summary.isError && (
        <Card>
          <CardContent className="pt-5 text-sm text-[var(--danger)]">
            {apiErrorMessage(summary.error)}
          </CardContent>
        </Card>
      )}

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <StatCard
          title="Total Jobs"
          value={s ? s.jobs.total : "—"}
          icon={Activity}
          hint={s ? `${s.jobs.active} active` : undefined}
        />
        <StatCard
          title="Paused / Disabled"
          value={s ? `${s.jobs.paused} / ${s.jobs.disabled}` : "—"}
          icon={CheckCircle2}
        />
        <StatCard
          title="Total Executions"
          value={s ? s.executions.total : "—"}
          icon={Clock}
          hint={s ? `${s.executions.last_24h["succeeded"] ?? 0} ok · ${s.executions.last_24h["failed"] ?? 0} failed (24h)` : undefined}
        />
        <StatCard
          title="Failed (24h)"
          value={s ? s.executions.last_24h["failed"] ?? 0 : "—"}
          icon={XCircle}
        />
        <StatCard
          title="Active Workers"
          value={s ? `${s.workers.online}/${s.workers.total}` : "—"}
          icon={Server}
        />
        <StatCard
          title="Queue Backlog"
          value={s?.queue ? s.queue.messages : "—"}
          icon={ListChecks}
          hint={s?.queue ? `${s.queue.consumers} consumer(s)` : "broker unreachable"}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Execution Trends</CardTitle>
              <CardDescription>Executions per hour, last 24h</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {summary.isLoading ? (
              <TableSkeleton />
            ) : (
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={chartData} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                    <defs>
                      <linearGradient id="execFill" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="var(--primary)" stopOpacity={0.35} />
                        <stop offset="100%" stopColor="var(--primary)" stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                    <XAxis dataKey="label" tick={{ fontSize: 10, fill: "var(--text-muted)" }} interval={3} />
                    <YAxis tick={{ fontSize: 10, fill: "var(--text-muted)" }} allowDecimals={false} width={30} />
                    <Tooltip
                      contentStyle={{
                        background: "var(--bg)", border: "1px solid var(--border)",
                        borderRadius: 8, fontSize: 12,
                      }}
                    />
                    <Area type="monotone" dataKey="count" stroke="var(--primary)" fill="url(#execFill)" strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Recent Activity</CardTitle>
              <CardDescription>Latest executions</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {summary.isLoading ? (
              <TableSkeleton />
            ) : !s?.recent_executions.length ? (
              <div className="flex h-48 flex-col items-center justify-center gap-2 text-center">
                <Activity className="size-8 text-[var(--text-muted)]" />
                <p className="text-sm text-[var(--text-muted)]">
                  No activity yet. Create your first job to get started.
                </p>
              </div>
            ) : (
              <ul className="divide-y divide-[var(--border)]">
                {s.recent_executions.map((ex) => (
                  <li key={ex.id} className="flex items-center justify-between gap-3 py-2.5">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-[var(--text)]">
                        Job #{ex.job_id} · execution #{ex.id}
                      </p>
                      <p className="text-xs text-[var(--text-muted)]">
                        {formatDistanceToNow(new Date(ex.created_at), { addSuffix: true })}
                        {ex.worker_id ? ` · ${ex.worker_id.slice(0, 12)}` : ""}
                      </p>
                    </div>
                    <StatusBadge status={ex.status} />
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Execution Status Distribution</CardTitle>
          <CardDescription>All-time counts by status</CardDescription>
        </CardHeader>
        <CardContent>
          {summary.isLoading || !s ? (
            <TableSkeleton />
          ) : Object.keys(s.executions.by_status).length === 0 ? (
            <p className="py-6 text-center text-sm text-[var(--text-muted)]">No executions yet.</p>
          ) : (
            <div className="flex flex-wrap gap-3">
              {Object.entries(s.executions.by_status).map(([status, count]) => (
                <Link
                  key={status}
                  to={`/executions?status=${status}`}
                  className="flex items-center gap-2 rounded-lg border border-[var(--border)] px-3 py-2 text-sm hover:bg-[var(--bg-subtle)]"
                >
                  <StatusBadge status={status} />
                  <span className="font-semibold text-[var(--text)]">{count}</span>
                </Link>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
