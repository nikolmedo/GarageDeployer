import { Skeleton } from "@/components/ui/skeleton";

interface LoadingSkeletonProps {
  variant?: "card" | "row" | "text";
  count?: number;
}

export function LoadingSkeleton({ variant = "text", count = 3 }: LoadingSkeletonProps) {
  const items = Array.from({ length: count }, (_, i) => i);

  if (variant === "card") {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {items.map((i) => (
          <Skeleton key={i} className="h-32 w-full rounded-xl" />
        ))}
      </div>
    );
  }

  if (variant === "row") {
    return (
      <div className="flex flex-col gap-2">
        {items.map((i) => (
          <Skeleton key={i} className="h-10 w-full rounded-lg" />
        ))}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-2">
      {items.map((i) => (
        <Skeleton key={i} className="h-4 w-full max-w-sm rounded" />
      ))}
    </div>
  );
}
