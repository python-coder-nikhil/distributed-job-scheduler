import { useQuery } from "@tanstack/react-query";
import { api, apiErrorMessage } from "@/lib/api";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { TableSkeleton } from "@/components/ui/skeleton";

interface SystemSettings {
  environment: string;
  services: Record<string, string>;
  auth: Record<string, string | number>;
  scheduler: Record<string, string | number>;
  worker: Record<string, string | number>;
  endpoints: Record<string, string>;
}

function humanize(key: string) {
  return key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function SettingsSection({ title, description, data }: { title: string; description: string; data: Record<string, string | number> }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent>
        <div className="space-y-2 text-sm">
          {Object.entries(data).map(([k, v]) => (
            <div key={k} className="flex justify-between gap-4">
              <span className="text-[var(--text-muted)]">{humanize(k)}</span>
              <span className="font-mono text-xs text-right break-all">{String(v)}</span>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

export function SettingsPage() {
  const settings = useQuery<SystemSettings>({
    queryKey: ["system-settings"],
    queryFn: async () => (await api.get("/settings")).data,
    retry: false,
  });

  if (settings.isLoading) return <TableSkeleton />;
  if (settings.isError)
    return <p className="text-sm text-[var(--danger)]">{apiErrorMessage(settings.error)}</p>;

  const s = settings.data!;
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-[var(--text)]">Settings</h1>
          <p className="text-sm text-[var(--text-muted)]">Runtime configuration — managed via environment variables</p>
        </div>
        <Badge variant="info">{s.environment}</Badge>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <SettingsSection title="Services" description="Component versions" data={s.services} />
        <SettingsSection title="Authentication" description="Token lifetimes and rate limits" data={s.auth} />
        <SettingsSection title="Scheduler" description="Dispatch and lease tuning" data={s.scheduler} />
        <SettingsSection title="Worker" description="Execution concurrency" data={s.worker} />
        <Card className="md:col-span-2">
          <CardHeader>
            <CardTitle>Connected Services</CardTitle>
            <CardDescription>Non-secret endpoint locations (credentials redacted)</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="space-y-2 text-sm">
              {Object.entries(s.endpoints).map(([k, v]) => (
                <div key={k} className="flex justify-between gap-4">
                  <span className="text-[var(--text-muted)] capitalize">{k}</span>
                  <span className="font-mono text-xs text-right break-all">{v}</span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
