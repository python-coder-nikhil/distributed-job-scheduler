import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from "recharts";
import { api } from "@/lib/api";
import type { Page, PlatformSummary } from "@/types";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { TableSkeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/badge";

const PIE_COLORS = ["#10b981", "#f59e0b", "#3b82f6", "#ef4444", "#8b5cf6", "#64748b", "#ec4899"];

export function AnalyticsPage() {
  const summary = useQuery<PlatformSummary>({
    queryKey: ["summary"],
    queryFn: async () => (await api.get("/summary")).data,
    refetchInterval: 30000,
  });

  const jobs = useQuery<Page<{ id: number; name: string; task_type: string; status: string }>>({
    queryKey: ["analytics-jobs"],
    queryFn: async () => (await api.get("/jobs/", { params: { page_size: 100 } })).data,
  });

  const s = summary.data;
  const byStatus = Object.entries(s?.executions.by_status ?? {}).map(([name, value]) => ({ name, value }));
  const hourly = (s?.hourly ?? []).filter((h) => h.count > 0);
  const taskTypes = new Map<string, number>();
  jobs.data?.data.forEach((j) => taskTypes.set(j.task_type, (taskTypes.get(j.task_type) ?? 0) + 1));
  const taskTypeData = [...taskTypes.entries()].map(([name, value]) => ({ name, value }));

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold text-[var(--text)]">Analytics</h1>
        <p className="text-sm text-[var(--text-muted)]">
          Execution volume and distribution across the platform
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Executions by Status</CardTitle>
            <CardDescription>All-time distribution</CardDescription>
          </CardHeader>
          <CardContent>
            {summary.isLoading ? (
              <TableSkeleton />
            ) : !byStatus.length ? (
              <p className="py-10 text-center text-sm text-[var(--text-muted)]">No executions yet.</p>
            ) : (
              <div className="flex items-center gap-4">
                <div className="h-52 w-52 shrink-0">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie data={byStatus} dataKey="value" nameKey="name" innerRadius={45} outerRadius={80} paddingAngle={2}>
                        {byStatus.map((_, i) => (
                          <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
                <ul className="space-y-1.5 text-sm">
                  {byStatus.map((d, i) => (
                    <li key={d.name} className="flex items-center gap-2">
                      <span className="size-2.5 rounded-full" style={{ background: PIE_COLORS[i % PIE_COLORS.length] }} />
                      <StatusBadge status={d.name} />
                      <span className="ml-auto font-semibold">{d.value}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Jobs by Task Type</CardTitle>
            <CardDescription>Registered task handlers in use</CardDescription>
          </CardHeader>
          <CardContent>
            {jobs.isLoading ? (
              <TableSkeleton />
            ) : !taskTypeData.length ? (
              <p className="py-10 text-center text-sm text-[var(--text-muted)]">No jobs yet.</p>
            ) : (
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={taskTypeData} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                    <XAxis dataKey="name" tick={{ fontSize: 11, fill: "var(--text-muted)" }} />
                    <YAxis tick={{ fontSize: 10, fill: "var(--text-muted)" }} allowDecimals={false} width={30} />
                    <Tooltip
                      contentStyle={{
                        background: "var(--bg)", border: "1px solid var(--border)",
                        borderRadius: 8, fontSize: 12,
                      }}
                    />
                    <Bar dataKey="value" fill="var(--primary)" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Hourly Execution Volume</CardTitle>
          <CardDescription>Executions per hour over the last 24h (non-zero hours)</CardDescription>
        </CardHeader>
        <CardContent>
          {summary.isLoading ? (
            <TableSkeleton />
          ) : !hourly.length ? (
            <p className="py-10 text-center text-sm text-[var(--text-muted)]">
              No executions in the last 24 hours.{" "}
              <Link to="/jobs/new" className="text-[var(--primary)] hover:underline">Create a job</Link> to see activity.
            </p>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={hourly} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                  <XAxis
                    dataKey="hour"
                    tick={{ fontSize: 10, fill: "var(--text-muted)" }}
                    tickFormatter={(v: string) => new Date(v).toLocaleTimeString([], { hour: "2-digit" })}
                  />
                  <YAxis tick={{ fontSize: 10, fill: "var(--text-muted)" }} allowDecimals={false} width={30} />
                  <Tooltip
                    labelFormatter={(v) => new Date(String(v)).toLocaleString()}
                    contentStyle={{
                      background: "var(--bg)", border: "1px solid var(--border)",
                      borderRadius: 8, fontSize: 12,
                    }}
                  />
                  <Bar dataKey="count" fill="var(--primary)" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
