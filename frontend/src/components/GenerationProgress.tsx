"use client";

import { useEffect, useState } from "react";
import { Progress } from "@/components/ui/progress";

interface GenerationProgressProps {
  active: boolean;
  label?: string;
}

// The backend runs generation as a single synchronous, awaited call (no incremental
// progress events exist), so this renders a fake, interval-driven progress bar that
// creeps toward 90% while `active` is true and never claims completion on its own.
export function GenerationProgress({ active, label }: GenerationProgressProps) {
  const [value, setValue] = useState(0);

  useEffect(() => {
    if (!active) return;
    // Compute progress from elapsed time inside the interval callback (not synchronously
    // in the effect body) so each activation naturally starts back near 0 on its first tick.
    const start = Date.now();
    const interval = setInterval(() => {
      const elapsedRatio = Math.min((Date.now() - start) / 8000, 1);
      setValue(Math.min(90, elapsedRatio * 90));
    }, 200);
    return () => clearInterval(interval);
  }, [active]);

  if (!active) return null;

  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm text-muted-foreground">{label ?? "Working..."}</p>
      <Progress value={value} />
    </div>
  );
}
