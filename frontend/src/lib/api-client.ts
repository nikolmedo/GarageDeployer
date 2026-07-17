import type {
  ProjectResponse,
  CreateProjectRequest,
  GenerationResponse,
  GenerateRequest,
  IterateRequest,
  BuildResponse,
  BuildRequest,
  DeploymentResponse,
  ServiceResponse,
  ProvisionDatabaseRequest,
  ConnectionStringResponse,
  DockerImage,
  DockerContainer,
  SystemHealth,
  FileListResponse,
  FileContentResponse,
  GitStatusResponse,
  GitDiffResponse,
  CommitInfo,
  CommitRequest,
  ImportProjectRequest,
  GenerationStartResponse,
  GenerationProgressResponse,
} from "./api-types";

// Tolerates an empty string on purpose: in the future docker-compose+nginx same-origin
// mode, NEXT_PUBLIC_API_URL would be set to "" so requests resolve relative to the
// current origin (nginx proxies /api/ to the backend). Do not add a fallback that
// would coerce "" back to a default host.
const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const V1 = `${API_BASE}/api/v1`;

const API_KEY_STORAGE_KEY = "gd_api_key";

/** Read the stored API key (empty string if unset or running server-side). */
export function getApiKey(): string {
  if (typeof window === "undefined") return "";
  return window.localStorage.getItem(API_KEY_STORAGE_KEY) ?? "";
}

/** Persist the API key so subsequent requests attach it as a Bearer token. */
export function setApiKey(key: string): void {
  if (typeof window === "undefined") return;
  if (key) window.localStorage.setItem(API_KEY_STORAGE_KEY, key);
  else window.localStorage.removeItem(API_KEY_STORAGE_KEY);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const key = getApiKey();
  const authHeader: Record<string, string> = key ? { Authorization: `Bearer ${key}` } : {};
  const res = await fetch(`${V1}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...authHeader, ...init?.headers },
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(`${init?.method ?? "GET"} ${path} -> ${res.status}: ${body}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const createProject = (body: CreateProjectRequest) =>
  request<ProjectResponse>("/projects", { method: "POST", body: JSON.stringify(body) });
export const listProjects = () => request<ProjectResponse[]>("/projects");
export const getProject = (id: string) => request<ProjectResponse>(`/projects/${id}`);
export const deleteProject = (id: string) => request<void>(`/projects/${id}`, { method: "DELETE" });

// Generation runs as a background task on the backend: the POST answers 202
// immediately; progress arrives via getGenerationProgress or the WS stream.
export const triggerGeneration = (projectId: string, body: GenerateRequest) =>
  request<GenerationStartResponse>(`/projects/${projectId}/generations`, {
    method: "POST",
    body: JSON.stringify(body),
  });
export const getGenerationProgress = (projectId: string, generationId: string) =>
  request<GenerationProgressResponse>(`/projects/${projectId}/generations/${generationId}/progress`);
export const listGenerations = (projectId: string) =>
  request<GenerationResponse[]>(`/projects/${projectId}/generations`);
export const getGeneration = (projectId: string, generationId: string) =>
  request<GenerationResponse>(`/projects/${projectId}/generations/${generationId}`);
export const iterateGeneration = (projectId: string, generationId: string, body: IterateRequest) =>
  request<GenerationResponse>(`/projects/${projectId}/generations/${generationId}/iterate`, {
    method: "POST",
    body: JSON.stringify(body),
  });

export const triggerBuild = (projectId: string, body: BuildRequest) =>
  request<BuildResponse>(`/projects/${projectId}/builds`, { method: "POST", body: JSON.stringify(body) });
export const listBuilds = (projectId: string) =>
  request<BuildResponse[]>(`/projects/${projectId}/builds`);
export const getBuildStatus = (projectId: string, buildId: string) =>
  request<BuildResponse>(`/projects/${projectId}/builds/${buildId}`);

export const deployProject = (projectId: string) =>
  request<DeploymentResponse>(`/projects/${projectId}/deploy`, { method: "POST" });
export const stopDeployment = (deploymentId: string) =>
  request<DeploymentResponse>(`/deployments/${deploymentId}/stop`, { method: "POST" });
export const getDeploymentStatus = (deploymentId: string) =>
  request<DeploymentResponse>(`/deployments/${deploymentId}`);
export const listDeployments = (projectId: string) =>
  request<DeploymentResponse[]>(`/projects/${projectId}/deployments`);

export const provisionDatabase = (projectId: string, body: ProvisionDatabaseRequest) =>
  request<ServiceResponse>(`/projects/${projectId}/databases`, { method: "POST", body: JSON.stringify(body) });
export const getConnectionString = (dbId: string) =>
  request<ConnectionStringResponse>(`/databases/${dbId}/connection-string`);
export const deprovisionDatabase = (dbId: string) =>
  request<void>(`/databases/${dbId}`, { method: "DELETE" });

/** Workspace file paths are POSIX-relative; encode each segment but keep "/"
 * separators so FastAPI's `{path:path}` converter sees the original layout. */
function encodePath(path: string): string {
  return path.split("/").map(encodeURIComponent).join("/");
}

export const listProjectFiles = (projectId: string) =>
  request<FileListResponse>(`/projects/${projectId}/files`);
export const getProjectFile = (projectId: string, path: string) =>
  request<FileContentResponse>(`/projects/${projectId}/files/${encodePath(path)}`);
export const saveProjectFile = (projectId: string, path: string, content: string) =>
  request<void>(`/projects/${projectId}/files/${encodePath(path)}`, {
    method: "PUT",
    body: JSON.stringify({ content }),
  });
export const deleteProjectFile = (projectId: string, path: string) =>
  request<void>(`/projects/${projectId}/files/${encodePath(path)}`, { method: "DELETE" });
export const materializeWorkspace = (projectId: string, generationId: string) =>
  request<void>(`/projects/${projectId}/workspace/materialize`, {
    method: "POST",
    body: JSON.stringify({ generation_id: generationId }),
  });

export const getGitStatus = (projectId: string) =>
  request<GitStatusResponse>(`/projects/${projectId}/git/status`);
export const getGitDiff = (projectId: string, path?: string) =>
  request<GitDiffResponse>(
    `/projects/${projectId}/git/diff${path ? `?path=${encodeURIComponent(path)}` : ""}`,
  );
export const commitChanges = (projectId: string, body: CommitRequest) =>
  request<CommitInfo>(`/projects/${projectId}/git/commits`, {
    method: "POST",
    body: JSON.stringify(body),
  });
export const listCommits = (projectId: string, limit = 50) =>
  request<CommitInfo[]>(`/projects/${projectId}/git/commits?limit=${limit}`);

export const importProject = (body: ImportProjectRequest) =>
  request<ProjectResponse>("/projects/import", { method: "POST", body: JSON.stringify(body) });

export const getSystemHealth = () => request<SystemHealth>("/system/health");
export const getResourceEstimate = (projectId: string) =>
  request<Record<string, number>>(`/system/resources/${projectId}`);
export const listImages = () => request<DockerImage[]>("/system/images");
export const listContainers = () => request<DockerContainer[]>("/system/containers");
