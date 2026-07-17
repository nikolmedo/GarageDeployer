"use client";

import dynamic from "next/dynamic";
import { X } from "lucide-react";
import { cn } from "@/lib/utils";

// Monaco touches `window`/`self` at import time, so it must never be
// server-rendered. MonacoLoader also swaps the CDN loader for the bundled
// monaco-editor package (self-hosted servers may be offline).
const MonacoEditor = dynamic(() => import("./MonacoLoader"), {
  ssr: false,
  loading: () => <p className="p-4 text-sm text-muted-foreground">Loading editor...</p>,
});

const LANGUAGE_BY_EXTENSION: Record<string, string> = {
  ts: "typescript",
  tsx: "typescript",
  mts: "typescript",
  cts: "typescript",
  js: "javascript",
  jsx: "javascript",
  mjs: "javascript",
  cjs: "javascript",
  py: "python",
  json: "json",
  md: "markdown",
  html: "html",
  htm: "html",
  css: "css",
  scss: "scss",
  less: "less",
  yaml: "yaml",
  yml: "yaml",
  toml: "ini",
  sh: "shell",
  bash: "shell",
  sql: "sql",
  xml: "xml",
  svg: "xml",
  go: "go",
  rs: "rust",
  java: "java",
  rb: "ruby",
  php: "php",
  c: "c",
  h: "c",
  cpp: "cpp",
  hpp: "cpp",
  cs: "csharp",
  env: "ini",
  ini: "ini",
  txt: "plaintext",
};

export function languageForPath(path: string): string {
  const name = path.split("/").pop() ?? path;
  const lower = name.toLowerCase();
  if (lower === "dockerfile" || lower.startsWith("dockerfile.")) return "dockerfile";
  if (lower === "makefile") return "makefile";
  const ext = lower.includes(".") ? lower.split(".").pop()! : "";
  return LANGUAGE_BY_EXTENSION[ext] ?? "plaintext";
}

export interface OpenFileTab {
  path: string;
  dirty: boolean;
}

interface MonacoPaneProps {
  openFiles: OpenFileTab[];
  activePath: string | null;
  /** Content of the active file; undefined while it is still loading. */
  value: string | undefined;
  readOnly: boolean;
  onSelectTab: (path: string) => void;
  onCloseTab: (path: string) => void;
  onChange: (path: string, content: string) => void;
}

export function MonacoPane({
  openFiles,
  activePath,
  value,
  readOnly,
  onSelectTab,
  onCloseTab,
  onChange,
}: MonacoPaneProps) {
  return (
    <div className="flex h-full flex-col">
      <div className="flex shrink-0 items-center overflow-x-auto border-b border-border" role="tablist">
        {openFiles.map((file) => {
          const isActive = file.path === activePath;
          const name = file.path.split("/").pop() ?? file.path;
          return (
            <div
              key={file.path}
              role="tab"
              aria-selected={isActive}
              className={cn(
                "group flex shrink-0 cursor-pointer items-center gap-1.5 border-r border-border px-3 py-1.5 font-mono text-xs",
                isActive ? "bg-background text-foreground" : "bg-muted/40 text-muted-foreground hover:text-foreground",
              )}
              title={file.path}
              onClick={() => onSelectTab(file.path)}
            >
              <span>{name}</span>
              {file.dirty && <span className="size-1.5 rounded-full bg-primary" aria-label="unsaved changes" />}
              <button
                type="button"
                aria-label={`Close ${file.path}`}
                className="rounded p-0.5 opacity-40 hover:bg-muted hover:opacity-100"
                onClick={(e) => {
                  e.stopPropagation();
                  onCloseTab(file.path);
                }}
              >
                <X className="size-3" />
              </button>
            </div>
          );
        })}
      </div>

      <div className="min-h-0 flex-1">
        {activePath === null ? (
          <div className="flex h-full items-center justify-center">
            <p className="text-sm text-muted-foreground">Select a file to start editing.</p>
          </div>
        ) : value === undefined ? (
          <p className="p-4 text-sm text-muted-foreground">Loading {activePath}...</p>
        ) : (
          <MonacoEditor
            // The app forces the dark class on <html>, so a fixed dark theme matches.
            theme="vs-dark"
            path={activePath}
            language={languageForPath(activePath)}
            value={value}
            options={{
              readOnly,
              minimap: { enabled: false },
              fontSize: 13,
              scrollBeyondLastLine: false,
              automaticLayout: true,
            }}
            onChange={(next) => onChange(activePath, next ?? "")}
          />
        )}
      </div>
    </div>
  );
}
