"use client";
import { useEffect, useState } from "react";
import type { DeploymentResponse } from "./api-types";
import { getApiKey } from "./api-client";

function wsBase(): string {
  const httpBase = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
  return httpBase.replace(/^http/, "ws") + "/api/v1";
}

/** Browsers can't set Authorization headers on `new WebSocket(url)`, so the API key
 * travels as a `?api_key=` query param (matches backend `require_api_key_ws`). */
function wsAuthQuery(): string {
  const key = getApiKey();
  return key ? `?api_key=${encodeURIComponent(key)}` : "";
}

export interface BuildLogState {
  lines: string[];
  status: "connecting" | "streaming" | "complete" | "error";
  finalStatus?: "success" | "failed";
}

/**
 * Mirrors the backend's poll-and-close WebSocket at
 * /api/v1/projects/{projectId}/builds/{buildId}/logs (see routes/builds.py):
 * the server sends plain-text log lines, then a single final JSON frame
 * `{"event":"complete","status":"success"|"failed"}` before closing.
 */
export function useBuildLogsSocket(projectId: string, buildId: string | null): BuildLogState {
  const [state, setState] = useState<BuildLogState>({ lines: [], status: "connecting" });

  useEffect(() => {
    if (!buildId) return;
    // Note: this hook assumes callers remount it (e.g. via a `key={buildId}` on the
    // consuming component) when switching to a different build id, so state naturally
    // resets to its initial value rather than needing a synchronous setState here.
    const ws = new WebSocket(
      `${wsBase()}/projects/${projectId}/builds/${buildId}/logs${wsAuthQuery()}`,
    );

    ws.onopen = () => setState((s) => ({ ...s, status: "streaming" }));
    ws.onmessage = (ev) => {
      try {
        const parsed = JSON.parse(ev.data);
        if (parsed?.event === "complete") {
          setState((s) => ({ ...s, status: "complete", finalStatus: parsed.status }));
          return;
        }
      } catch {
        // Not JSON -> plain log line, fall through.
      }
      setState((s) => ({ ...s, lines: [...s.lines, ev.data] }));
    };
    ws.onerror = () => setState((s) => ({ ...s, status: "error" }));
    ws.onclose = () => setState((s) => (s.status === "streaming" ? { ...s, status: "complete" } : s));

    return () => ws.close();
  }, [projectId, buildId]);

  return state;
}

/**
 * Mirrors the backend's poll-and-close WebSocket at
 * /api/v1/deployments/{deploymentId}/status (see routes/deployments.py): the server
 * sends repeated DeploymentResponse-shaped JSON frames until the deployment reaches
 * a terminal state (running/failed/stopped), then closes.
 */
export function useDeploymentStatusSocket(deploymentId: string | null) {
  const [status, setStatus] = useState<DeploymentResponse | null>(null);
  const [connState, setConnState] = useState<"connecting" | "open" | "closed">("connecting");

  useEffect(() => {
    if (!deploymentId) return;
    const ws = new WebSocket(`${wsBase()}/deployments/${deploymentId}/status${wsAuthQuery()}`);
    ws.onopen = () => setConnState("open");
    ws.onmessage = (ev) => setStatus(JSON.parse(ev.data));
    ws.onclose = () => setConnState("closed");
    return () => ws.close();
  }, [deploymentId]);

  return { status, connState };
}
