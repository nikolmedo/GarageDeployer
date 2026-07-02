"use client";

import { useEffect, useRef } from "react";
import { ScrollArea } from "@/components/ui/scroll-area";
import { StatusBadge } from "@/components/StatusBadge";
import { useBuildLogsSocket } from "@/lib/websocket";

interface BuildLogProps {
  projectId: string;
  buildId: string;
}

// Callers should mount this with `key={buildId}` when the build id can change while the
// component stays in the same JSX position, so the underlying socket/state resets cleanly
// (see lib/websocket.ts).
export function BuildLog({ projectId, buildId }: BuildLogProps) {
  const { lines, status, finalStatus } = useBuildLogsSocket(projectId, buildId);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [lines]);

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-2 text-sm">
        <span className="text-muted-foreground">Connection: {status}</span>
        {finalStatus && <StatusBadge status={finalStatus} />}
      </div>
      <ScrollArea className="h-72 rounded-lg border border-border bg-black/40 p-3">
        <pre className="whitespace-pre-wrap font-mono text-xs">
          {lines.length === 0 ? "Waiting for logs..." : lines.join("\n")}
        </pre>
        <div ref={bottomRef} />
      </ScrollArea>
    </div>
  );
}
