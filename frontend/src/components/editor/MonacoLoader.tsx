"use client";

// Monaco worker strategy: bundle monaco from node_modules instead of the
// @monaco-editor/react default (jsdelivr CDN), because this dashboard targets
// self-hosted home servers that may have no internet access. Workers are wired
// through `self.MonacoEnvironment.getWorker` with `new Worker(new URL(...))`
// so the bundler emits them as local assets.
//
// This module is only ever loaded via `next/dynamic(..., { ssr: false })`
// (see MonacoPane), so `self` is always the browser here.
import * as monaco from "monaco-editor";
import { loader } from "@monaco-editor/react";
import Editor from "@monaco-editor/react";

self.MonacoEnvironment = {
  getWorker(_workerId: string, label: string): Worker {
    switch (label) {
      case "json":
        return new Worker(new URL("monaco-editor/esm/vs/language/json/json.worker.js", import.meta.url));
      case "css":
      case "scss":
      case "less":
        return new Worker(new URL("monaco-editor/esm/vs/language/css/css.worker.js", import.meta.url));
      case "html":
      case "handlebars":
      case "razor":
        return new Worker(new URL("monaco-editor/esm/vs/language/html/html.worker.js", import.meta.url));
      case "typescript":
      case "javascript":
        return new Worker(new URL("monaco-editor/esm/vs/language/typescript/ts.worker.js", import.meta.url));
      default:
        return new Worker(new URL("monaco-editor/esm/vs/editor/editor.worker.js", import.meta.url));
    }
  },
};

loader.config({ monaco });

export default Editor;
