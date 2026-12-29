import { cva, type VariantProps } from "class-variance-authority";
import type { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium",
  {
    variants: {
      variant: {
        default: "bg-[var(--bg-subtle)] text-[var(--text-muted)]",
        success: "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
        warning: "bg-amber-500/10 text-amber-600 dark:text-amber-400",
        danger: "bg-red-500/10 text-red-600 dark:text-red-400",
        info: "bg-sky-500/10 text-sky-600 dark:text-sky-400",
        primary: "bg-[var(--primary)]/10 text-[var(--primary)]",
      },
    },
    defaultVariants: { variant: "default" },
  },
);

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement>, VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

const STATUS_VARIANTS: Record<string, "success" | "warning" | "danger" | "info" | "primary" | "default"> = {
  succeeded: "success",
  completed: "success",
  active: "success",
  online: "success",
  running: "info",
  queued: "info",
  pending: "warning",
  retrying: "warning",
  scheduled: "primary",
  paused: "warning",
  disabled: "default",
  failed: "danger",
  dead_lettered: "danger",
  cancelled: "default",
  offline: "default",
  stale: "warning",
  busy: "info",
};

export function StatusBadge({ status, className }: { status: string; className?: string }) {
  return (
    <Badge variant={STATUS_VARIANTS[status] ?? "default"} className={className}>
      <span className="size-1.5 rounded-full bg-current" />
      {status.replace(/_/g, " ")}
    </Badge>
  );
}
