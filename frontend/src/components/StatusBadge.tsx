import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { statusVariant, statusVariantClasses } from "@/lib/status-colors";

interface StatusBadgeProps {
  status: string;
}

export function StatusBadge({ status }: StatusBadgeProps) {
  const variant = statusVariant(status);
  return (
    <Badge variant="outline" className={cn("uppercase tracking-wide", statusVariantClasses[variant])}>
      {status}
    </Badge>
  );
}
