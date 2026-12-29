import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { Plus, RefreshCw, Search } from "lucide-react";
import { api } from "@/lib/api";
import type { JobListItem, JobStatus, Page } from "@/types";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { TableSkeleton } from "@/components/ui/skeleton";
import { apiErrorMessage } from "@/lib/api";
import { formatDistanceToNow } from "date-fns";

const STATUSES: JobStatus[] = ["active", "paused", "disabled"];

export function JobsPage() {
  const [params, setParams] = useSearchParams();
  const [search, setSearch] = useState(params.get("q") ?? "");
  const page = Number(params.get("page") ?? 1);
  const status = params.get("status") ?? "";
  const taskType = params.get("task_type") ?? "";

  const query = useQuery<Page<JobListItem>>({
    queryKey: ["jobs", page, status, taskType, params.get("q")],
    queryFn: async () => {
      const res = await api.get("/jobs/", {
        params: {
          page,
          page_size: 15,
          q: params.get("q") || undefined,
          status: status || undefined,
          task_type: taskType || undefined,
        },
      });
      return res.data;
    },
  });

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next);
  };

  const totalPages = query.data ? Math.max(1, Math.ceil(query.data.meta.total / query.data.meta.page_size)) : 1;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[var(--text)]">Jobs</h1>
          <p className="text-sm text-[var(--text-muted)]">
            {query.data ? `${query.data.meta.total} job${query.data.meta.total === 1 ? "" : "s"}` : "Loading…"}
          </p>
        </div>
        <Button asChild>
          <Link to="/jobs/new"><Plus className="size-4" /> New Job</Link>
        </Button>
      </div>

      <Card className="p-3">
        <div className="flex flex-wrap gap-2">
          <form
            className="relative min-w-52 flex-1"
            onSubmit={(e) => {
              e.preventDefault();
              setParam("q", search);
            }}
          >
            <Search className="absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by name or task type…"
              className="pl-8"
            />
          </form>
          <Select value={status} onChange={(e) => setParam("status", e.target.value)} className="w-36">
            <option value="">All statuses</option>
            {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
          </Select>
          <Select value={taskType} onChange={(e) => setParam("task_type", e.target.value)} className="w-44">
            <option value="">All task types</option>
            {[...new Set(query.data?.data.map((j) => j.task_type) ?? [])].map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </Select>
          <Button variant="outline" size="icon" onClick={() => query.refetch()} aria-label="Refresh">
            <RefreshCw className={query.isFetching ? "size-4 animate-spin" : "size-4"} />
          </Button>
        </div>
      </Card>

      <Card className="overflow-hidden">
        {query.isLoading ? (
          <TableSkeleton />
        ) : query.isError ? (
          <div className="p-10 text-center text-sm text-[var(--danger)]">{apiErrorMessage(query.error)}</div>
        ) : !query.data?.data.length ? (
          <div className="flex flex-col items-center gap-2 p-12 text-center">
            <p className="font-medium text-[var(--text)]">No jobs yet</p>
            <p className="text-sm text-[var(--text-muted)]">Create your first job to start scheduling work.</p>
            <Button asChild className="mt-2"><Link to="/jobs/new">Create Job</Link></Button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-left text-xs uppercase tracking-wide text-[var(--text-muted)]">
                  <th className="px-5 py-3 font-medium">ID</th>
                  <th className="px-5 py-3 font-medium">Name</th>
                  <th className="px-5 py-3 font-medium">Task Type</th>
                  <th className="px-5 py-3 font-medium">Priority</th>
                  <th className="px-5 py-3 font-medium">Status</th>
                  <th className="px-5 py-3 font-medium">Schedules</th>
                  <th className="px-5 py-3 font-medium">Created</th>
                </tr>
              </thead>
              <tbody>
                {query.data.data.map((job) => (
                  <tr key={job.id} className="border-b border-[var(--border)] last:border-0 hover:bg-[var(--bg-subtle)]/50">
                    <td className="px-5 py-3 font-mono text-xs text-[var(--text-muted)]">#{job.id}</td>
                    <td className="px-5 py-3">
                      <Link to={`/jobs/${job.id}`} className="font-medium text-[var(--primary)] hover:underline">
                        {job.name}
                      </Link>
                    </td>
                    <td className="px-5 py-3"><Badge className="font-mono">{job.task_type}</Badge></td>
                    <td className="px-5 py-3 text-[var(--text-muted)]">P{job.priority}</td>
                    <td className="px-5 py-3"><StatusBadge status={job.status} /></td>
                    <td className="px-5 py-3 text-[var(--text-muted)]">
                      {job.schedules.length ? job.schedules.map((s) => s.kind).join(", ") : "—"}
                    </td>
                    <td className="px-5 py-3 text-xs text-[var(--text-muted)]">
                      {formatDistanceToNow(new Date(job.created_at), { addSuffix: true })}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {totalPages > 1 && (
        <div className="flex items-center justify-between text-sm text-[var(--text-muted)]">
          <span>Page {page} of {totalPages}</span>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setParam("page", String(page - 1))}>
              Previous
            </Button>
            <Button variant="outline" size="sm" disabled={page >= totalPages} onClick={() => setParam("page", String(page + 1))}>
              Next
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
