"use client";

import { useQuery } from "@tanstack/react-query";
import { getResourceEstimate } from "@/lib/api-client";
import { queryKeys } from "@/lib/query-keys";
import { LoadingSkeleton } from "@/components/LoadingSkeleton";

interface ResourceGaugeProps {
  projectId: string;
}

export function ResourceGauge({ projectId }: ResourceGaugeProps) {
  const { data, isLoading, isError, error } = useQuery({
    queryKey: queryKeys.resourceEstimate(projectId),
    queryFn: () => getResourceEstimate(projectId),
  });

  if (isLoading) return <LoadingSkeleton variant="row" count={3} />;
  if (isError) {
    return <p className="text-sm text-status-danger">Failed to load resource estimate: {(error as Error).message}</p>;
  }

  const entries = Object.entries(data ?? {});
  if (entries.length === 0) {
    return <p className="text-sm text-muted-foreground">No resource estimate available.</p>;
  }

  return (
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
      {entries.map(([label, value]) => (
        <div key={label} className="rounded-lg border border-border px-3 py-2">
          <dt className="text-xs uppercase tracking-wide text-muted-foreground">{label}</dt>
          <dd className="text-lg font-semibold">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
