import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { Download, Plus, RefreshCw, Search, XCircle } from "lucide-react";
import { toast } from "sonner";
import { api, apiErrorMessage } from "@/lib/api";
import type { JobListItem, JobStatus, Page } from "@/types";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { TableSkeleton } from "@/components/ui/skeleton";
import { formatDistanceToNow } from "date-fns";

const STATUSES: JobStatus[] = ["active", "paused", "disabled"];
const SORTS = [
  { value: "created_at:desc", label: "Newest first" },
  { value: "created_at:asc", label: "Oldest first" },
  { value: "name:asc", label: "Name A–Z" },
  { value: "name:desc", label: "Name Z–A" },
  { value: "priority:asc", label: "Priority (high→low)" },
  { value: "priority:desc", label: "Priority (low→high)" },
] as const;

function nextRun(job: JobListItem): string | null {
  const times = job.schedules
    .filter((s) => s.enabled && s.next_run_at)
    .map((s) => s.next_run_at as string)
    .sort();
  return times[0] ?? null;
}

function exportCsv(rows: JobListItem[]) {
  const header = [
    "id", "name", "task_type", "priority", "status",
    "next_run_at", "last_execution_at", "created_at",
  ];
  const esc = (v: unknown) => `"${String(v ?? "").replaceAll('"', '""')}"`;
  const lines = [header.join(",")];
  for (const j of rows) {
    lines.push(
      [
        j.id, j.name, j.task_type, j.priority, j.status,
        nextRun(j) ?? "", j.last_execution_at ?? "", j.created_at,
      ].map(esc).join(","),
    );
  }
  const blob = new Blob([lines.join("\n")], { type: "text/csv" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `jobs-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

export function JobsPage() {
  const [params, setParams] = useSearchParams();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState(params.get("q") ?? "");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const page = Number(params.get("page") ?? 1);
  const status = params.get("status") ?? "";
  const taskType = params.get("task_type") ?? "";
  const priority = params.get("priority") ?? "";
  const sortParam = params.get("sort") ?? "created_at:desc";
  const [sort, order] = sortParam.split(":");
  const dateFrom = params.get("from") ?? "";
  const dateTo = params.get("to") ?? "";

  const query = useQuery<Page<JobListItem>>({
    queryKey: ["jobs", page, status, taskType, priority, sortParam, dateFrom, dateTo, params.get("q")],
    queryFn: async () => {
      const res = await api.get("/jobs/", {
        params: {
          page,
          page_size: 15,
          q: params.get("q") || undefined,
          status: status || undefined,
          task_type: taskType || undefined,
          priority: priority || undefined,
          sort,
          order,
          created_after: dateFrom || undefined,
          created_before: dateTo ? `${dateTo}T23:59:59` : undefined,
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

  const bulkCancel = useMutation({
    mutationFn: async (ids: number[]) => {
      const results = await Promise.allSettled(
        ids.map((id) => api.post(`/jobs/${id}/cancel`)),
      );
      const failed = results.filter((r) => r.status === "rejected").length;
      return { ok: results.length - failed, failed };
    },
    onSuccess: ({ ok, failed }) => {
      if (failed) toast.warning(`Cancelled ${ok} job(s); ${failed} failed`);
      else toast.success(`Cancelled ${ok} job(s)`);
      setSelected(new Set());
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: (e) => toast.error(apiErrorMessage(e)),
  });

  const rows = query.data?.data ?? [];
  const allSelected = rows.length > 0 && rows.every((j) => selected.has(j.id));
  const toggleAll = () => {
    setSelected(allSelected ? new Set() : new Set(rows.map((j) => j.id)));
  };
  const toggleOne = (id: number) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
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
        <div className="flex gap-2">
          <Button
            variant="outline"
            disabled={!rows.length}
            onClick={() => exportCsv(rows)}
          >
            <Download className="size-4" /> Export CSV
          </Button>
          <Button asChild>
            <Link to="/jobs/new"><Plus className="size-4" /> New Job</Link>
          </Button>
        </div>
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
          <Select value={priority} onChange={(e) => setParam("priority", e.target.value)} className="w-32">
            <option value="">All priorities</option>
            {Array.from({ length: 10 }, (_, i) => i + 1).map((p) => (
              <option key={p} value={p}>P{p}</option>
            ))}
          </Select>
          <Select value={sortParam} onChange={(e) => setParam("sort", e.target.value)} className="w-44">
            {SORTS.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
          </Select>
          <Input
            type="date"
            value={dateFrom}
            onChange={(e) => setParam("from", e.target.value)}
            className="w-40"
            aria-label="Created after"
            title="Created after"
          />
          <Input
            type="date"
            value={dateTo}
            onChange={(e) => setParam("to", e.target.value)}
            className="w-40"
            aria-label="Created before"
            title="Created before"
          />
          <Button variant="outline" size="icon" onClick={() => query.refetch()} aria-label="Refresh">
            <RefreshCw className={query.isFetching ? "size-4 animate-spin" : "size-4"} />
          </Button>
        </div>
      </Card>

      {selected.size > 0 && (
        <Card className="flex items-center justify-between p-3">
          <span className="text-sm text-[var(--text-muted)]">
            {selected.size} job{selected.size === 1 ? "" : "s"} selected
          </span>
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setSelected(new Set())}
            >
              <XCircle className="size-4" /> Clear
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={bulkCancel.isPending}
              onClick={() => bulkCancel.mutate([...selected])}
            >
              {bulkCancel.isPending ? "Cancelling…" : "Cancel selected"}
            </Button>
          </div>
        </Card>
      )}

      <Card className="overflow-hidden">
        {query.isLoading ? (
          <TableSkeleton />
        ) : query.isError ? (
          <div className="p-10 text-center text-sm text-[var(--danger)]">{apiErrorMessage(query.error)}</div>
        ) : !query.data?.data.length ? (
          <div className="flex flex-col items-center gap-2 p-12 text-center">
            <p className="font-medium text-[var(--text)]">No jobs match</p>
            <p className="text-sm text-[var(--text-muted)]">Try adjusting your filters, or create a new job.</p>
            <Button asChild className="mt-2"><Link to="/jobs/new">Create Job</Link></Button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-left text-xs uppercase tracking-wide text-[var(--text-muted)]">
                  <th className="w-10 px-4 py-3">
                    <input
                      type="checkbox"
                      checked={allSelected}
                      onChange={toggleAll}
                      className="size-4 accent-[var(--primary)]"
                      aria-label="Select all jobs"
                    />
                  </th>
                  <th className="px-3 py-3 font-medium">ID</th>
                  <th className="px-3 py-3 font-medium">Name</th>
                  <th className="px-3 py-3 font-medium">Task Type</th>
                  <th className="px-3 py-3 font-medium">Priority</th>
                  <th className="px-3 py-3 font-medium">Status</th>
                  <th className="px-3 py-3 font-medium">Next Run</th>
                  <th className="px-3 py-3 font-medium">Last Run</th>
                  <th className="px-3 py-3 font-medium">Created</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((job) => (
                  <tr key={job.id} className="border-b border-[var(--border)] last:border-0 hover:bg-[var(--bg-subtle)]/50">
                    <td className="px-4 py-3">
                      <input
                        type="checkbox"
                        checked={selected.has(job.id)}
                        onChange={() => toggleOne(job.id)}
                        className="size-4 accent-[var(--primary)]"
                        aria-label={`Select job ${job.name}`}
                      />
                    </td>
                    <td className="px-3 py-3 font-mono text-xs text-[var(--text-muted)]">#{job.id}</td>
                    <td className="px-3 py-3">
                      <Link to={`/jobs/${job.id}`} className="font-medium text-[var(--primary)] hover:underline">
                        {job.name}
                      </Link>
                    </td>
                    <td className="px-3 py-3"><Badge className="font-mono">{job.task_type}</Badge></td>
                    <td className="px-3 py-3 text-[var(--text-muted)]">P{job.priority}</td>
                    <td className="px-3 py-3"><StatusBadge status={job.status} /></td>
                    <td className="px-3 py-3 text-xs text-[var(--text-muted)]">
                      {nextRun(job)
                        ? formatDistanceToNow(new Date(nextRun(job)!), { addSuffix: true })
                        : "—"}
                    </td>
                    <td className="px-3 py-3 text-xs text-[var(--text-muted)]">
                      {job.last_execution_at
                        ? formatDistanceToNow(new Date(job.last_execution_at), { addSuffix: true })
                        : "—"}
                    </td>
                    <td className="px-3 py-3 text-xs text-[var(--text-muted)]">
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
