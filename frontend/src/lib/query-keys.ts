export const queryKeys = {
  projects: ["projects"] as const,
  project: (id: string) => ["projects", id] as const,
  generations: (projectId: string) => ["projects", projectId, "generations"] as const,
  generation: (projectId: string, genId: string) => ["projects", projectId, "generations", genId] as const,
  builds: (projectId: string) => ["projects", projectId, "builds"] as const,
  build: (projectId: string, buildId: string) => ["projects", projectId, "builds", buildId] as const,
  deployments: (projectId: string) => ["projects", projectId, "deployments"] as const,
  deployment: (id: string) => ["deployments", id] as const,
  connectionString: (dbId: string) => ["databases", dbId, "connection-string"] as const,
  resourceEstimate: (projectId: string) => ["system", "resources", projectId] as const,
  images: ["system", "images"] as const,
  containers: ["system", "containers"] as const,
};
