"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Group, Panel, Separator } from "react-resizable-panels";
import { ArrowLeft, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { FileTree } from "@/components/editor/FileTree";
import { MonacoPane, type OpenFileTab } from "@/components/editor/MonacoPane";
import { GitPanel } from "@/components/editor/GitPanel";
import { listProjectFiles, getProjectFile, saveProjectFile } from "@/lib/api-client";
import { queryKeys } from "@/lib/query-keys";
import { useGenerationStreamSocket, type GenerationStreamState } from "@/lib/websocket";
import { toast } from "@/lib/toast";

interface EditorShellProps {
  projectId: string;
  /** When present, the shell tails the generation WS stream: files pop into
   * the tree as they arrive and the editor stays read-only until complete. */
  generationId: string | null;
}

export function EditorShell({ projectId, generationId }: EditorShellProps) {
  const queryClient = useQueryClient();

  const [openPaths, setOpenPaths] = useState<string[]>([]);
  const [activePath, setActivePath] = useState<string | null>(null);
  // path -> full edited (unsaved) content.
  const [dirty, setDirty] = useState<Record<string, string>>({});

  const stream = useGenerationStreamSocket(projectId, generationId);
  const isStreaming =
    generationId !== null && (stream.status === "connecting" || stream.status === "streaming");
  // Until the generation completes, streamed files exist only in the WS frames
  // (the workspace is materialized on completion), so serve content from them.
  const useStreamedContent = generationId !== null && stream.status !== "complete";
  const streamedByPath = useMemo(
    () => new Map(stream.files.map((f) => [f.path, f.content])),
    [stream.files],
  );

  const filesQuery = useQuery({
    queryKey: queryKeys.projectFiles(projectId),
    queryFn: () => listProjectFiles(projectId),
  });

  const treePaths = useMemo(() => {
    const paths = new Set((filesQuery.data?.files ?? []).map((f) => f.path));
    if (useStreamedContent) for (const f of stream.files) paths.add(f.path);
    return [...paths];
  }, [filesQuery.data, stream.files, useStreamedContent]);

  const activeIsStreamed = useStreamedContent && activePath !== null && streamedByPath.has(activePath);
  const fileQuery = useQuery({
    queryKey: queryKeys.projectFile(projectId, activePath ?? ""),
    queryFn: () => getProjectFile(projectId, activePath!),
    enabled: activePath !== null && !activeIsStreamed,
  });

  const activeContent =
    activePath === null
      ? undefined
      : (dirty[activePath] ??
        (activeIsStreamed ? streamedByPath.get(activePath) : fileQuery.data?.content));

  const openFile = useCallback((path: string) => {
    setOpenPaths((prev) => (prev.includes(path) ? prev : [...prev, path]));
    setActivePath(path);
  }, []);

  const closeFile = (path: string) => {
    if (path in dirty && !window.confirm(`Discard unsaved changes in ${path}?`)) return;
    setDirty((prev) => {
      const next = { ...prev };
      delete next[path];
      return next;
    });
    setOpenPaths((prev) => {
      const next = prev.filter((p) => p !== path);
      if (activePath === path) setActivePath(next[next.length - 1] ?? null);
      return next;
    });
  };

  const handleChange = (path: string, content: string) => {
    if (isStreaming) return; // Editor is read-only while streaming.
    setDirty((prev) => ({ ...prev, [path]: content }));
  };

  const saveMutation = useMutation({
    mutationFn: ({ path, content }: { path: string; content: string }) =>
      saveProjectFile(projectId, path, content),
    onSuccess: (_data, { path, content }) => {
      // Seed the cache with what we just wrote, then invalidate so the list
      // (sizes) and git status refresh.
      queryClient.setQueryData(queryKeys.projectFile(projectId, path), { path, content });
      setDirty((prev) => {
        const next = { ...prev };
        // Only clear if the buffer still matches what was saved (the user may
        // have kept typing while the request was in flight).
        if (next[path] === content) delete next[path];
        return next;
      });
      queryClient.invalidateQueries({ queryKey: queryKeys.projectFiles(projectId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.gitStatus(projectId) });
      toast.success(`Saved ${path}.`);
    },
    onError: (error: Error, { path }) => toast.error(`Failed to save ${path}: ${error.message}`),
  });

  const saveActiveFile = useCallback(() => {
    if (activePath === null || !(activePath in dirty) || saveMutation.isPending) return;
    saveMutation.mutate({ path: activePath, content: dirty[activePath] });
  }, [activePath, dirty, saveMutation]);

  // Ctrl+S / Cmd+S saves the active file (and never opens the browser dialog).
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        saveActiveFile();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [saveActiveFile]);

  // Warn before leaving the page with unsaved changes.
  const hasDirty = Object.keys(dirty).length > 0;
  useEffect(() => {
    if (!hasDirty) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [hasDirty]);

  // As streamed files arrive, open the latest one in the editor. This is the
  // render-phase "adjust state when data changes" pattern (avoids an effect).
  const latestStreamedPath =
    useStreamedContent && stream.files.length > 0 ? stream.files[stream.files.length - 1].path : null;
  const [openedStreamPath, setOpenedStreamPath] = useState<string | null>(null);
  if (latestStreamedPath !== null && latestStreamedPath !== openedStreamPath) {
    setOpenedStreamPath(latestStreamedPath);
    setOpenPaths((prev) => (prev.includes(latestStreamedPath) ? prev : [...prev, latestStreamedPath]));
    setActivePath(latestStreamedPath);
  }

  // When the generation completes, the backend materializes the workspace:
  // refetch the real file list/contents and git state.
  useEffect(() => {
    if (stream.status !== "complete" || generationId === null) return;
    queryClient.invalidateQueries({ queryKey: queryKeys.projectFiles(projectId) });
    queryClient.invalidateQueries({ queryKey: queryKeys.gitStatus(projectId) });
    queryClient.invalidateQueries({ queryKey: queryKeys.gitLog(projectId) });
    queryClient.invalidateQueries({ queryKey: queryKeys.generations(projectId) });
    toast.success("Generation complete.");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stream.status, generationId]);

  const openFiles: OpenFileTab[] = openPaths.map((path) => ({ path, dirty: path in dirty }));
  const highlightPaths = useMemo(
    () => (isStreaming ? new Set(stream.files.map((f) => f.path)) : undefined),
    [isStreaming, stream.files],
  );
  const dirtyPaths = useMemo(() => new Set(Object.keys(dirty)), [dirty]);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="flex shrink-0 items-center gap-3 border-b border-border px-3 py-2">
        <Button
          variant="ghost"
          size="sm"
          render={
            <Link href={`/projects/${projectId}`}>
              <ArrowLeft className="size-4" />
              Project
            </Link>
          }
        />
        <span className="truncate font-mono text-xs text-muted-foreground">{activePath ?? ""}</span>
        <div className="ml-auto flex items-center gap-3">
          {generationId !== null && <GenerationBanner stream={stream} />}
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={saveActiveFile}
            disabled={activePath === null || !(activePath in dirty) || saveMutation.isPending}
            title="Ctrl+S / Cmd+S"
          >
            {saveMutation.isPending ? "Saving..." : "Save"}
          </Button>
        </div>
      </header>

      <Group orientation="horizontal" className="min-h-0 flex-1">
        <Panel defaultSize="18%" minSize="10%" className="h-full">
          <div className="h-full overflow-y-auto border-r border-border">
            {filesQuery.isLoading ? (
              <p className="p-3 text-sm text-muted-foreground">Loading files...</p>
            ) : filesQuery.isError ? (
              <p className="p-3 text-sm text-destructive">Failed to load files.</p>
            ) : (
              <FileTree
                paths={treePaths}
                selectedPath={activePath}
                onSelect={openFile}
                dirtyPaths={dirtyPaths}
                highlightPaths={highlightPaths}
              />
            )}
          </div>
        </Panel>
        <Separator className="w-1 shrink-0 bg-border transition-colors hover:bg-primary/40 data-[dragging]:bg-primary/60" />
        <Panel defaultSize="57%" minSize="30%" className="h-full">
          <MonacoPane
            openFiles={openFiles}
            activePath={activePath}
            value={activeContent}
            readOnly={isStreaming}
            onSelectTab={setActivePath}
            onCloseTab={closeFile}
            onChange={handleChange}
          />
        </Panel>
        <Separator className="w-1 shrink-0 bg-border transition-colors hover:bg-primary/40 data-[dragging]:bg-primary/60" />
        <Panel defaultSize="25%" minSize="15%" className="h-full">
          <div className="h-full border-l border-border">
            <GitPanel projectId={projectId} />
          </div>
        </Panel>
      </Group>
    </div>
  );
}

function GenerationBanner({ stream }: { stream: GenerationStreamState }) {
  if (stream.status === "failed" || stream.status === "error") {
    return (
      <span className="text-xs text-destructive">
        Generation failed{stream.error ? `: ${stream.error}` : "."}
      </span>
    );
  }
  if (stream.status === "complete") {
    return (
      <span className="text-xs text-muted-foreground">
        Generation complete — {stream.files.length} file{stream.files.length === 1 ? "" : "s"}.
      </span>
    );
  }
  return (
    <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
      <Loader2 className="size-3.5 animate-spin" />
      Generating... {stream.files.length} file{stream.files.length === 1 ? "" : "s"} so far
    </span>
  );
}
