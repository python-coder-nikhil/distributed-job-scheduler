import { useState } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Play, Pause, RefreshCw, Ban, Trash2, Link2, Unlink } from "lucide-react";
import { api, apiErrorMessage } from "@/lib/api";
import type { Execution, Job, Page } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { TableSkeleton } from "@/components/ui/skeleton";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { toast } from "sonner";
import { format } from "date-fns";

function fmt(iso: string | null | undefined) {
  return iso ? format(new Date(iso), "MMM d, HH:mm:ss") : "—";
}

function InfoRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-4 border-b border-[var(--border)] py-2 text-sm last:border-0">
      <span className="text-[var(--text-muted)]">{label}</span>
      <span className="text-right font-medium text-[var(--text)]">{value}</span>
    </div>
  );
}

export function JobDetailPage() {
  const { id } = useParams<{ id: string }>();
  const jobId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [depId, setDepId] = useState("");

  const jobQuery = useQuery<Job>({
    queryKey: ["job", jobId],
    queryFn: async () => (await api.get(`/jobs/${jobId}`)).data,
    enabled: Number.isFinite(jobId),
  });

  const execQuery = useQuery<Page<Execution>>({
    queryKey: ["job-executions", jobId],
    queryFn: async () => (await api.get(`/jobs/${jobId}/executions`, { params: { page_size: 10 } })).data,
    enabled: Number.isFinite(jobId),
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["job", jobId] });
    queryClient.invalidateQueries({ queryKey: ["job-executions", jobId] });
    queryClient.invalidateQueries({ queryKey: ["jobs"] });
  };

  const action = useMutation({
    mutationFn: async (v: { action: string }) => {
      if (v.action === "delete") return api.delete(`/jobs/${jobId}`);
      return api.post(`/jobs/${jobId}/${v.action}`);
    },
    onSuccess: (_d, v) => {
      toast.success(v.action === "delete" ? "Job deleted" : `Job ${v.action}d`.replace("executed", "executed"));
      if (v.action === "delete") navigate("/jobs");
      else invalidate();
    },
    onError: (e) => toast.error(apiErrorMessage(e)),
  });

  const depMutation = useMutation({
    mutationFn: async (v: { add?: number; remove?: number }) => {
      if (v.add) return api.post(`/jobs/${jobId}/dependencies`, { depends_on_job_id: v.add });
      return api.delete(`/jobs/${jobId}/dependencies/${v.remove}`);
    },
    onSuccess: (_d, v) => {
      toast.success(v.add ? "Dependency added" : "Dependency removed");
      setDepId("");
      invalidate();
    },
    onError: (e) => toast.error(apiErrorMessage(e)),
  });

  if (jobQuery.isLoading) {
    return <div className="space-y-4"><TableSkeleton rows={8} /></div>;
  }
  if (jobQuery.isError || !jobQuery.data) {
    return (
      <div className="space-y-4">
        <Button variant="outline" size="sm" asChild><Link to="/jobs"><ArrowLeft className="size-4" /> Back</Link></Button>
        <Card><CardContent className="p-10 text-center text-sm text-[var(--danger)]">
          {apiErrorMessage(jobQuery.error) || "Job not found"}
        </CardContent></Card>
      </div>
    );
  }

  const job = jobQuery.data;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Button variant="outline" size="icon" asChild><Link to="/jobs"><ArrowLeft className="size-4" /></Link></Button>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold text-[var(--text)]">{job.name}</h1>
              <StatusBadge status={job.status} />
            </div>
            <p className="text-sm text-[var(--text-muted)]">#{job.id} · {job.task_type}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" onClick={() => action.mutate({ action: "execute" })} disabled={action.isPending || job.status !== "active"}>
            <Play className="size-3.5" /> Run now
          </Button>
          {job.status === "active" ? (
            <Button size="sm" variant="secondary" onClick={() => action.mutate({ action: "pause" })}>
              <Pause className="size-3.5" /> Pause
            </Button>
          ) : job.status === "paused" ? (
            <Button size="sm" variant="secondary" onClick={() => action.mutate({ action: "resume" })}>
              <RefreshCw className="size-3.5" /> Resume
            </Button>
          ) : null}
          <Button size="sm" variant="outline" onClick={() => action.mutate({ action: "cancel" })}>
            <Ban className="size-3.5" /> Cancel runs
          </Button>
          <Button size="sm" variant="destructive" onClick={() => setConfirmDelete(true)}>
            <Trash2 className="size-3.5" /> Delete
          </Button>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Configuration</CardTitle></CardHeader>
          <CardContent className="px-5">
            <InfoRow label="Description" value={job.description || "—"} />
            <InfoRow label="Task type" value={<Badge className="font-mono">{job.task_type}</Badge>} />
            <InfoRow label="Priority" value={`P${job.priority}`} />
            <InfoRow label="Timeout" value={`${job.timeout_seconds}s`} />
            <InfoRow label="Max retries" value={job.max_retries} />
            <InfoRow label="Retry delay" value={`${job.retry_delay_seconds}s`} />
            <InfoRow label="Created" value={fmt(job.created_at)} />
            <InfoRow label="Payload" value={
              <code className="block max-w-55 truncate rounded bg-[var(--bg-subtle)] px-1.5 py-0.5 text-xs">
                {JSON.stringify(job.payload)}
              </code>
            } />
          </CardContent>
        </Card>

        <div className="space-y-4">
        <Card>
          <CardHeader><CardTitle>Schedules</CardTitle></CardHeader>
          <CardContent>
            {job.schedules.length === 0 ? (
              <p className="text-sm text-[var(--text-muted)]">No schedules — manual execution only.</p>
            ) : (
              <ul className="space-y-3">
                {job.schedules.map((s) => (
                  <li key={s.id} className="rounded-lg border border-[var(--border)] p-3 text-sm">
                    <div className="flex items-center justify-between">
                      <Badge variant={s.kind === "cron" ? "primary" : "info"}>{s.kind}</Badge>
                      <StatusBadge status={s.enabled ? "active" : "disabled"} />
                    </div>
                    <p className="mt-2 font-mono text-xs text-[var(--text)]">
                      {s.kind === "cron" ? s.cron_expr : fmt(s.run_at)}
                    </p>
                    <p className="mt-1 text-xs text-[var(--text-muted)]">
                      TZ: {s.timezone} · next: {fmt(s.next_run_at)}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><Link2 className="size-4" /> Dependencies</CardTitle>
            <CardDescription>Runs only after these jobs succeed</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {(job.dependencies ?? []).length === 0 ? (
              <p className="text-sm text-[var(--text-muted)]">No dependencies.</p>
            ) : (
              <ul className="space-y-2">
                {(job.dependencies ?? []).map((d) => (
                  <li key={d.id} className="flex items-center justify-between rounded-lg border border-[var(--border)] px-3 py-2 text-sm">
                    <Link to={`/jobs/${d.depends_on_job_id}`} className="font-medium text-[var(--primary)] hover:underline">
                      {d.depends_on_name ?? `#${d.depends_on_job_id}`}
                    </Link>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="size-7"
                      disabled={depMutation.isPending}
                      onClick={() => depMutation.mutate({ remove: d.depends_on_job_id })}
                      aria-label={`Remove dependency ${d.depends_on_name ?? d.depends_on_job_id}`}
                    >
                      <Unlink className="size-3.5" />
                    </Button>
                  </li>
                ))}
              </ul>
            )}
            <form
              className="flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                const n = Number(depId);
                if (Number.isInteger(n) && n > 0) depMutation.mutate({ add: n });
              }}
            >
              <Input
                value={depId}
                onChange={(e) => setDepId(e.target.value)}
                placeholder="Job ID to depend on"
                inputMode="numeric"
                className="h-8 text-sm"
              />
              <Button type="submit" size="sm" variant="outline" disabled={depMutation.isPending || !depId}>
                Add
              </Button>
            </form>
          </CardContent>
        </Card>
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Recent Executions</CardTitle>
          <CardDescription>Latest runs for this job</CardDescription>
        </CardHeader>
        <CardContent className="px-0 pb-0">
          {execQuery.isLoading ? (
            <TableSkeleton rows={4} />
          ) : !execQuery.data?.data.length ? (
            <p className="px-5 pb-5 text-sm text-[var(--text-muted)]">No executions yet.</p>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="border-y border-[var(--border)] text-left text-xs uppercase tracking-wide text-[var(--text-muted)]">
                  <th className="px-5 py-2 font-medium">ID</th>
                  <th className="px-5 py-2 font-medium">Status</th>
                  <th className="px-5 py-2 font-medium">Attempt</th>
                  <th className="px-5 py-2 font-medium">Worker</th>
                  <th className="px-5 py-2 font-medium">Queued</th>
                  <th className="px-5 py-2 font-medium">Finished</th>
                </tr>
              </thead>
              <tbody>
                {execQuery.data.data.map((ex) => (
                  <tr key={ex.id} className="border-b border-[var(--border)] last:border-0">
                    <td className="px-5 py-2 font-mono text-xs">#{ex.id}</td>
                    <td className="px-5 py-2"><StatusBadge status={ex.status} /></td>
                    <td className="px-5 py-2 text-[var(--text-muted)]">{ex.attempt}/{ex.max_attempts}</td>
                    <td className="px-5 py-2 font-mono text-xs text-[var(--text-muted)]">{ex.worker_id ?? "—"}</td>
                    <td className="px-5 py-2 text-xs text-[var(--text-muted)]">{fmt(ex.queued_at)}</td>
                    <td className="px-5 py-2 text-xs text-[var(--text-muted)]">{fmt(ex.finished_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>

      <ConfirmDialog
        open={confirmDelete}
        title={`Delete job "${job.name}"?`}
        description="This permanently deletes the job, its schedules, executions, and logs. This cannot be undone."
        confirmLabel="Delete"
        destructive
        loading={action.isPending}
        onConfirm={() => action.mutate({ action: "delete" })}
        onCancel={() => setConfirmDelete(false)}
      />
    </div>
  );
}
