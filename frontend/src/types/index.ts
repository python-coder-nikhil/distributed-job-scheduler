export type JobStatus = "active" | "paused" | "disabled";
export type ExecutionStatus =
  | "pending" | "queued" | "running" | "succeeded"
  | "failed" | "retrying" | "cancelled" | "dead_lettered";
export type WorkerStatus = "online" | "busy" | "stale" | "offline";
export type ScheduleKind = "once" | "cron";

export interface Schedule {
  id?: number;
  job_id?: number;
  kind: ScheduleKind;
  run_at?: string | null;
  cron_expr?: string | null;
  timezone: string;
  enabled: boolean;
  next_run_at?: string | null;
  last_run_at?: string | null;
  created_at?: string;
}

export interface Dependency {
  id: number;
  job_id: number;
  depends_on_job_id: number;
  depends_on_name: string | null;
}

export interface Job {
  id: number;
  name: string;
  description: string;
  task_type: string;
  payload: Record<string, unknown>;
  priority: number;
  timeout_seconds: number;
  max_retries: number;
  retry_delay_seconds: number;
  status: JobStatus;
  owner_id: number;
  created_at: string;
  updated_at: string;
  schedules: Schedule[];
  dependencies?: Dependency[];
}

export interface JobListItem {
  id: number;
  name: string;
  task_type: string;
  priority: number;
  status: JobStatus;
  created_at: string;
  last_execution_at: string | null;
  schedules: Schedule[];
}

export interface Execution {
  id: number;
  job_id: number;
  worker_id: string | null;
  status: ExecutionStatus;
  attempt: number;
  max_attempts: number;
  priority: number;
  scheduled_for: string | null;
  queued_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
  cancel_requested?: boolean;
  created_at: string;
}

export interface Worker {
  id: string;
  hostname: string;
  status: WorkerStatus;
  concurrency: number;
  active_tasks: number;
  max_concurrency: number;
  task_handlers: string[];
  total_processed: number;
  total_failed: number;
  started_at: string;
  last_heartbeat_at: string | null;
  created_at: string;
}

export interface ScheduleListItem extends Schedule {
  id: number;
  job_id: number;
  next_run_at: string | null;
  last_run_at: string | null;
  created_at: string;
  job_name: string;
  job_status: JobStatus;
  task_type: string;
}

export interface QueueStats {
  name: string;
  messages: number;
  consumers: number;
}

export interface PageMeta {
  page: number;
  page_size: number;
  total: number;
}

export interface Page<T> {
  data: T[];
  meta: PageMeta;
}

export interface HourlyPoint {
  hour: string;
  count: number;
}

export interface PlatformSummary {
  jobs: { total: number; active: number; paused: number; disabled: number };
  executions: {
    total: number;
    by_status: Record<string, number>;
    last_24h: Record<string, number>;
  };
  workers: { total: number; online: number };
  queue: QueueStats | null;
  hourly: HourlyPoint[];
  recent_executions: Execution[];
}

export interface LogEntry {
  id: number;
  execution_id: number;
  job_id: number;
  level: string;
  message: string;
  timestamp: string;
}

export interface ReadinessResponse {
  status: string;
  environment: string;
  checks: Record<string, string>;
}
