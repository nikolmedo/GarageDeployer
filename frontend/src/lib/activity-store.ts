"use client";

// Known gap: the backend has no "list generations/builds/deployments for project X"
// endpoints (see routes/generation.py, routes/builds.py, routes/deployments.py --
// only get-by-id exists). Until a backend list endpoint is added (tracked as a future
// improvement), the dashboard tracks activity ids in the browser's localStorage so the
// Project Detail page can re-fetch by id and show recent history from THIS browser only.

interface ProjectActivity {
  generationIds: string[];
  buildIds: string[];
  deploymentIds: string[];
}

const STORAGE_KEY = "garagedeployer-activity";

function readAll(): Record<string, ProjectActivity> {
  if (typeof window === "undefined") return {};
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}");
  } catch {
    return {};
  }
}

function writeAll(data: Record<string, ProjectActivity>): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
}

function empty(): ProjectActivity {
  return { generationIds: [], buildIds: [], deploymentIds: [] };
}

export function getActivity(projectId: string): ProjectActivity {
  return readAll()[projectId] ?? empty();
}

function record(projectId: string, key: keyof ProjectActivity, id: string): void {
  const all = readAll();
  const current = all[projectId] ?? empty();
  if (!current[key].includes(id)) current[key] = [...current[key], id];
  all[projectId] = current;
  writeAll(all);
}

export const recordGeneration = (projectId: string, id: string) => record(projectId, "generationIds", id);
export const recordBuild = (projectId: string, id: string) => record(projectId, "buildIds", id);
export const recordDeployment = (projectId: string, id: string) => record(projectId, "deploymentIds", id);
