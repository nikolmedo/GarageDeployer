// TypeScript types mirroring src/garagedeployer/api/schemas.py (ground truth).
// UUID fields are typed as `string` since Pydantic serializes UUID to string over JSON.
// Fields typed `dict[int, int]` in Python (port_mapping) serialize to a JSON object with
// string keys, so port_mapping keys are `string` here even though Python indexes by int.

export type ServiceType = "web_app" | "api_backend" | "database" | "cache" | "worker";
export type DatabaseType = "postgresql" | "mysql" | "redis" | "mongodb" | "sqlite";
export type ProjectStatus = "draft" | "generating" | "building" | "deployed" | "failed" | "stopped";
export type GenerationStatus = "pending" | "generating" | "completed" | "failed";
export type BuildStatus = "queued" | "building" | "success" | "failed";
export type DeploymentStatus = "pending" | "in_progress" | "running" | "failed" | "stopped";

export interface ServiceCreate {
  name: string;
  type?: ServiceType;
  db_type?: DatabaseType | null;
  port_mapping?: Record<string, number>;
  env_vars?: Record<string, string>;
  volumes?: string[];
}

export interface ServiceResponse {
  id: string;
  name: string;
  type: ServiceType;
  db_type: DatabaseType | null;
  port_mapping: Record<string, number>;
  env_vars: Record<string, string>;
}

export interface ProjectResponse {
  id: string;
  name: string;
  status: ProjectStatus;
  created_at: string;
  services: ServiceResponse[];
}

export interface CreateProjectRequest {
  name: string;
  services?: ServiceCreate[];
}

export interface GenerationResponse {
  id: string;
  project_id: string;
  name: string;
  status: GenerationStatus;
  prompt: string;
  files: string[];
  feedback_history: string[];
  created_at: string;
}

export interface GenerateRequest {
  prompt: string;
  app_type?: string;
  services?: string[];
}

export interface IterateRequest {
  feedback: string;
}

export interface BuildResponse {
  id: string;
  project_id: string;
  name: string;
  status: BuildStatus;
  logs: string[];
  created_at: string;
}

export interface BuildRequest {
  generation_id: string;
}

export interface DeploymentResponse {
  id: string;
  project_id: string;
  name: string;
  status: DeploymentStatus;
  container_refs: Record<string, string>;
  created_at: string;
}

export interface ProvisionDatabaseRequest {
  db_type: string;
}

export interface ConnectionStringResponse {
  connection_string: string;
}

// The following two shapes are NOT Pydantic schemas -- they're hand-built dicts
// returned directly by system.py's /system/images and /system/containers routes
// (see route module docstring: "no domain port" for these, plain infra observability).
export interface DockerImage {
  id: string;
  tags: string[];
}

export interface DockerContainer {
  id: string;
  name: string;
  status: string;
}

// Also not a Pydantic schema -- system.py's /system/health returns a plain dict literal.
export interface SystemHealth {
  status: string;
  version: string;
  disk?: {
    total_bytes: number;
    used_bytes: number;
    percent_used: number;
    warning: boolean;
  };
}
