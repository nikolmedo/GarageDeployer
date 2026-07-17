"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { GitBranch } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { getGitStatus, getGitDiff, commitChanges, listCommits } from "@/lib/api-client";
import { queryKeys } from "@/lib/query-keys";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";
import type { GitChangeState } from "@/lib/api-types";

const STATE_BADGE: Record<GitChangeState, { label: string; className: string }> = {
  added: { label: "A", className: "bg-green-500/15 text-green-500" },
  modified: { label: "M", className: "bg-amber-500/15 text-amber-500" },
  deleted: { label: "D", className: "bg-red-500/15 text-red-500" },
  untracked: { label: "U", className: "bg-sky-500/15 text-sky-500" },
};

/** The api-client throws `"<METHOD> <path> -> <status>: <body>"` on non-2xx. */
function isGitUnavailable(error: unknown): boolean {
  return error instanceof Error && error.message.includes("-> 503");
}

function relativeTime(iso: string): string {
  const seconds = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  if (seconds < 60) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  return `${days}d ago`;
}

export function GitPanel({ projectId }: { projectId: string }) {
  const queryClient = useQueryClient();
  const [message, setMessage] = useState("");
  const [diffPath, setDiffPath] = useState<string | null>(null);

  const statusQuery = useQuery({
    queryKey: queryKeys.gitStatus(projectId),
    queryFn: () => getGitStatus(projectId),
    retry: (failureCount, error) => !isGitUnavailable(error) && failureCount < 2,
  });

  const logQuery = useQuery({
    queryKey: queryKeys.gitLog(projectId),
    queryFn: () => listCommits(projectId),
    enabled: statusQuery.isSuccess && statusQuery.data.initialized,
  });

  const diffQuery = useQuery({
    queryKey: [...queryKeys.gitStatus(projectId), "diff", diffPath],
    queryFn: () => getGitDiff(projectId, diffPath ?? undefined),
    enabled: diffPath !== null,
  });

  const commitMutation = useMutation({
    mutationFn: () => commitChanges(projectId, { message: message.trim() }),
    onSuccess: (commit) => {
      toast.success(`Committed ${commit.sha.slice(0, 7)}.`);
      setMessage("");
      setDiffPath(null);
      queryClient.invalidateQueries({ queryKey: queryKeys.gitStatus(projectId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.gitLog(projectId) });
    },
    onError: (error: Error) => toast.error(`Commit failed: ${error.message}`),
  });

  if (statusQuery.isLoading) {
    return <p className="p-3 text-sm text-muted-foreground">Loading git status...</p>;
  }

  if (statusQuery.isError) {
    if (isGitUnavailable(statusQuery.error)) {
      return (
        <div className="p-3">
          <p className="text-sm text-muted-foreground">
            Git is not installed on the host, so version control is unavailable. Install git on the
            server running GarageDeployer to enable commits and history.
          </p>
        </div>
      );
    }
    return (
      <div className="flex flex-col gap-2 p-3">
        <p className="text-sm text-destructive">Failed to load git status.</p>
        <Button type="button" variant="outline" size="sm" className="self-start" onClick={() => statusQuery.refetch()}>
          Retry
        </Button>
      </div>
    );
  }

  const status = statusQuery.data!;
  const commits = logQuery.data ?? [];

  return (
    <div className="flex h-full flex-col gap-4 overflow-y-auto p-3 text-sm">
      <div className="flex items-center gap-2 text-muted-foreground">
        <GitBranch className="size-3.5" />
        <span className="font-mono text-xs">{status.initialized ? status.branch : "no repository"}</span>
      </div>

      {!status.initialized && (
        <p className="text-xs text-muted-foreground">
          This workspace has no git repository yet. It will be initialized with your first commit.
        </p>
      )}

      <section className="flex flex-col gap-2">
        <h3 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Changes</h3>
        {status.clean ? (
          <p className="text-xs text-muted-foreground">Working tree clean.</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {status.changes.map((change) => (
              <li key={change.path}>
                <button
                  type="button"
                  className={cn(
                    "flex w-full items-center gap-2 rounded px-1 py-0.5 text-left hover:bg-muted",
                    diffPath === change.path && "bg-muted",
                  )}
                  onClick={() => setDiffPath(diffPath === change.path ? null : change.path)}
                >
                  <Badge variant="secondary" className={cn("size-4 justify-center px-0", STATE_BADGE[change.state].className)}>
                    {STATE_BADGE[change.state].label}
                  </Badge>
                  <span className="truncate font-mono text-xs">{change.path}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {diffPath !== null && (
        <section className="flex flex-col gap-1">
          <h3 className="truncate font-mono text-xs text-muted-foreground">{diffPath}</h3>
          {diffQuery.isLoading ? (
            <p className="text-xs text-muted-foreground">Loading diff...</p>
          ) : diffQuery.isError ? (
            <p className="text-xs text-destructive">Failed to load diff.</p>
          ) : (
            <DiffView diff={diffQuery.data!.diff} />
          )}
        </section>
      )}

      <section className="flex flex-col gap-2">
        <h3 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Commit</h3>
        <Textarea
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          placeholder="Commit message..."
          rows={2}
          disabled={commitMutation.isPending}
        />
        <Button
          type="button"
          size="sm"
          onClick={() => commitMutation.mutate()}
          disabled={status.clean || message.trim().length === 0 || commitMutation.isPending}
        >
          {commitMutation.isPending ? "Committing..." : "Commit"}
        </Button>
      </section>

      <section className="flex flex-col gap-2">
        <h3 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">History</h3>
        {!status.initialized || commits.length === 0 ? (
          <p className="text-xs text-muted-foreground">No commits yet.</p>
        ) : (
          <ul className="flex flex-col gap-1.5">
            {commits.map((commit) => (
              <li key={commit.sha} className="flex flex-col">
                <span className="truncate text-xs">{commit.message}</span>
                <span className="font-mono text-[11px] text-muted-foreground">
                  {commit.sha.slice(0, 7)} · {commit.author} · {relativeTime(commit.timestamp)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function DiffView({ diff }: { diff: string }) {
  if (!diff.trim()) {
    return <p className="text-xs text-muted-foreground">No diff available.</p>;
  }
  return (
    <pre className="max-h-64 overflow-auto rounded border border-border bg-muted/30 p-2 font-mono text-[11px] leading-relaxed">
      {diff.split("\n").map((line, i) => (
        <div
          key={i}
          className={cn(
            line.startsWith("+") && !line.startsWith("+++") && "text-green-500",
            line.startsWith("-") && !line.startsWith("---") && "text-red-500",
            line.startsWith("@@") && "text-sky-500",
          )}
        >
          {line || " "}
        </div>
      ))}
    </pre>
  );
}
