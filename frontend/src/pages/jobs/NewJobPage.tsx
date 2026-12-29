import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation } from "@tanstack/react-query";
import { api, apiErrorMessage } from "@/lib/api";
import type { Job, ScheduleKind } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label, FieldError, Select, Textarea } from "@/components/ui/input";
import { toast } from "sonner";

// Timezones — a practical subset; full IANA list available via `Intl.supportedValuesOf`
const TIMEZONES = [
  "UTC", "America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles",
  "America/Sao_Paulo", "Europe/London", "Europe/Berlin", "Europe/Paris",
  "Asia/Dubai", "Asia/Kolkata", "Asia/Singapore", "Asia/Tokyo", "Australia/Sydney",
];

const schema = z
  .object({
    name: z.string().min(1, "Name is required").max(255),
    description: z.string().max(5000).optional(),
    task_type: z.string().min(1, "Task type is required").max(100),
    payload: z.string().optional(),
    priority: z.number().int().min(1).max(10),
    timeout_seconds: z.number().int().min(1).max(86400),
    max_retries: z.number().int().min(0).max(20),
    retry_delay_seconds: z.number().int().min(0).max(86400),
    schedule_kind: z.enum(["none", "once", "cron"]),
    run_at: z.string().optional(),
    cron_expr: z.string().optional(),
    timezone: z.string().min(1),
    enabled: z.boolean(),
  })
  .superRefine((d, ctx) => {
    if (d.schedule_kind === "once" && !d.run_at) {
      ctx.addIssue({ code: "custom", path: ["run_at"], message: "Run date/time is required" });
    }
    if (d.schedule_kind === "cron" && !d.cron_expr?.trim()) {
      ctx.addIssue({ code: "custom", path: ["cron_expr"], message: "Cron expression is required" });
    }
    if (d.payload?.trim()) {
      try {
        JSON.parse(d.payload);
      } catch {
        ctx.addIssue({ code: "custom", path: ["payload"], message: "Payload must be valid JSON" });
      }
    }
  });

type FormData = z.infer<typeof schema>;

export function NewJobPage() {
  const navigate = useNavigate();
  const [payloadError, setPayloadError] = useState("");

  const { register, handleSubmit, watch, formState: { errors } } = useForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: {
      priority: 5,
      timeout_seconds: 300,
      max_retries: 3,
      retry_delay_seconds: 60,
      schedule_kind: "none",
      timezone: "UTC",
      enabled: true,
      payload: "{}",
    },
  });

  const scheduleKind = watch("schedule_kind");

  const mutation = useMutation({
    mutationFn: async (data: FormData) => {
      let payload: Record<string, unknown> = {};
      if (data.payload?.trim()) {
        try {
          payload = JSON.parse(data.payload);
        } catch {
          throw new Error("Payload must be valid JSON");
        }
      }
      const schedules =
        data.schedule_kind === "none"
          ? []
          : [
              {
                kind: data.schedule_kind as ScheduleKind,
                run_at: data.schedule_kind === "once" ? new Date(data.run_at!).toISOString() : null,
                cron_expr: data.schedule_kind === "cron" ? data.cron_expr : null,
                timezone: data.timezone,
                enabled: data.enabled,
              },
            ];
      return (await api.post<Job>("/jobs/", {
        name: data.name,
        description: data.description ?? "",
        task_type: data.task_type,
        payload,
        priority: data.priority,
        timeout_seconds: data.timeout_seconds,
        max_retries: data.max_retries,
        retry_delay_seconds: data.retry_delay_seconds,
        schedules,
      })).data;
    },
    onSuccess: (job) => {
      toast.success(`Job "${job.name}" created`);
      navigate(`/jobs/${job.id}`);
    },
    onError: (e) => {
      const msg = apiErrorMessage(e);
      setPayloadError(msg);
      toast.error(msg);
    },
  });

  const onSubmit = (d: FormData) => {
    setPayloadError("");
    mutation.mutate(d);
  };

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <div>
        <h1 className="text-xl font-bold text-[var(--text)]">Create Job</h1>
        <p className="text-sm text-[var(--text-muted)]">
          Define a task, its payload, retry policy, and optional schedule.
        </p>
      </div>

      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <Card>
          <CardHeader><CardTitle>General</CardTitle></CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <Label htmlFor="name">Job name *</Label>
              <Input id="name" placeholder="e.g. nightly-report" {...register("name")} />
              <FieldError>{errors.name?.message}</FieldError>
            </div>
            <div className="sm:col-span-2">
              <Label htmlFor="description">Description</Label>
              <Textarea id="description" placeholder="What does this job do?" {...register("description")} />
            </div>
            <div>
              <Label htmlFor="task_type">Task type *</Label>
              <Input id="task_type" placeholder="e.g. send_email" {...register("task_type")} />
              <p className="mt-1 text-xs text-[var(--text-muted)]">Must match a registered task handler.</p>
              <FieldError>{errors.task_type?.message}</FieldError>
            </div>
            <div>
              <Label htmlFor="priority">Priority (1 = highest, 10 = lowest)</Label>
              <Input id="priority" type="number" min={1} max={10} {...register("priority", { valueAsNumber: true })} />
              <FieldError>{errors.priority?.message}</FieldError>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Payload</CardTitle>
            <CardDescription>JSON object passed to the task handler</CardDescription>
          </CardHeader>
          <CardContent>
            <Textarea
              id="payload"
              className="min-h-32"
              placeholder='{"key": "value"}'
              {...register("payload")}
            />
            <FieldError>{errors.payload?.message}</FieldError>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Execution &amp; Retry</CardTitle></CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <div>
              <Label htmlFor="timeout_seconds">Timeout (seconds)</Label>
              <Input id="timeout_seconds" type="number" min={1} {...register("timeout_seconds", { valueAsNumber: true })} />
              <FieldError>{errors.timeout_seconds?.message}</FieldError>
            </div>
            <div>
              <Label htmlFor="max_retries">Max retries</Label>
              <Input id="max_retries" type="number" min={0} max={20} {...register("max_retries", { valueAsNumber: true })} />
              <FieldError>{errors.max_retries?.message}</FieldError>
            </div>
            <div className="sm:col-span-2">
              <Label htmlFor="retry_delay_seconds">Retry delay (seconds)</Label>
              <Input id="retry_delay_seconds" type="number" min={0} {...register("retry_delay_seconds", { valueAsNumber: true })} />
              <FieldError>{errors.retry_delay_seconds?.message}</FieldError>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Schedule</CardTitle>
            <CardDescription>Optional — leave as "None" to trigger manually only</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <div>
              <Label htmlFor="schedule_kind">Schedule type</Label>
              <Select id="schedule_kind" {...register("schedule_kind")}>
                <option value="none">None (manual only)</option>
                <option value="once">One-time</option>
                <option value="cron">Recurring (cron)</option>
              </Select>
            </div>
            <div>
              <Label htmlFor="timezone">Timezone</Label>
              <Select id="timezone" {...register("timezone")}>
                {TIMEZONES.map((tz) => <option key={tz} value={tz}>{tz}</option>)}
              </Select>
            </div>
            {scheduleKind === "once" && (
              <div className="sm:col-span-2">
                <Label htmlFor="run_at">Run at *</Label>
                <Input id="run_at" type="datetime-local" {...register("run_at")} />
                <FieldError>{errors.run_at?.message}</FieldError>
              </div>
            )}
            {scheduleKind === "cron" && (
              <div className="sm:col-span-2">
                <Label htmlFor="cron_expr">Cron expression *</Label>
                <Input id="cron_expr" placeholder="*/15 * * * *" className="font-mono" {...register("cron_expr")} />
                <p className="mt-1 text-xs text-[var(--text-muted)]">
                  Format: minute hour day-of-month month day-of-week (e.g. <code>0 9 * * 1-5</code> = weekdays at 9:00)
                </p>
                <FieldError>{errors.cron_expr?.message}</FieldError>
              </div>
            )}
            {scheduleKind !== "none" && (
              <label className="flex items-center gap-2 text-sm text-[var(--text)] sm:col-span-2">
                <input type="checkbox" className="size-4 accent-[var(--primary)]" {...register("enabled")} />
                Enable schedule immediately
              </label>
            )}
          </CardContent>
        </Card>

        {payloadError && <p className="text-sm text-[var(--danger)]">{payloadError}</p>}

        <div className="flex justify-end gap-2">
          <Button type="button" variant="outline" onClick={() => navigate("/jobs")}>Cancel</Button>
          <Button type="submit" disabled={mutation.isPending}>
            {mutation.isPending ? "Creating…" : "Create Job"}
          </Button>
        </div>
      </form>
    </div>
  );
}
