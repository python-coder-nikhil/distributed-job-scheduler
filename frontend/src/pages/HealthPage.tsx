import { useQuery } from "@tanstack/react-query";
import { api, apiErrorMessage } from "@/lib/api";
import type { ReadinessResponse } from "@/types";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { TableSkeleton } from "@/components/ui/skeleton";

interface HealthResponse {
  status: string;
  version: string;
}

export function HealthPage() {
  const health = useQuery<HealthResponse>({
    queryKey: ["health"],
    queryFn: async () => (await api.get("/health")).data,
    refetchInterval: 15000,
  });

  const ready = useQuery<ReadinessResponse>({
    queryKey: ["ready"],
    queryFn: async () => (await api.get("/health/ready")).data,
    refetchInterval: 15000,
    retry: false,
  });

  const checks = ready.data?.checks ?? {};

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold text-[var(--text)]">System Health</h1>
        <p className="text-sm text-[var(--text-muted)]">API and dependency status (auto-refreshes)</p>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>API</CardTitle>
            <CardDescription>Liveness probe</CardDescription>
          </CardHeader>
          <CardContent>
            {health.isLoading ? (
              <TableSkeleton />
            ) : (
              <div className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <span className="text-[var(--text-muted)]">Status</span>
                  <Badge variant={health.data?.status === "ok" ? "success" : "danger"}>
                    {health.data?.status ?? "unreachable"}
                  </Badge>
                </div>
                <div className="flex justify-between">
                  <span className="text-[var(--text-muted)]">Version</span>
                  <span className="font-mono text-xs">{health.data?.version ?? "—"}</span>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Readiness</CardTitle>
            <CardDescription>Postgres · RabbitMQ · Redis connectivity</CardDescription>
          </CardHeader>
          <CardContent>
            {ready.isLoading ? (
              <TableSkeleton />
            ) : ready.isError ? (
              <p className="text-sm text-[var(--danger)]">{apiErrorMessage(ready.error)}</p>
            ) : (
              <div className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <span className="text-[var(--text-muted)]">Overall</span>
                  <Badge variant={ready.data?.status === "ready" ? "success" : "warning"}>
                    {ready.data?.status}
                  </Badge>
                </div>
                {Object.entries(checks).map(([name, status]) => (
                  <div key={name} className="flex justify-between">
                    <span className="text-[var(--text-muted)] capitalize">{name}</span>
                    <Badge variant={status === "up" ? "success" : "danger"}>{status}</Badge>
                  </div>
                ))}
                <div className="flex justify-between pt-1">
                  <span className="text-[var(--text-muted)]">Environment</span>
                  <span className="font-mono text-xs">{ready.data?.environment}</span>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
