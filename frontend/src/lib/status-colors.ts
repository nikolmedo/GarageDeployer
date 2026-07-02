export type StatusVariant = "success" | "warning" | "danger" | "neutral";

const SUCCESS = new Set(["success", "deployed", "running", "completed"]);
const WARNING = new Set(["building", "generating", "in_progress", "pending", "queued"]);
const DANGER = new Set(["failed"]);
// Everything else (draft, stopped, and any unrecognized status) falls back to neutral.

export function statusVariant(status: string): StatusVariant {
  if (SUCCESS.has(status)) return "success";
  if (WARNING.has(status)) return "warning";
  if (DANGER.has(status)) return "danger";
  return "neutral";
}

export const statusVariantClasses: Record<StatusVariant, string> = {
  success: "bg-status-success/15 text-status-success border-status-success/30",
  warning: "bg-status-warning/15 text-status-warning border-status-warning/30",
  danger: "bg-status-danger/15 text-status-danger border-status-danger/30",
  neutral: "bg-status-neutral/15 text-status-neutral border-status-neutral/30",
};
