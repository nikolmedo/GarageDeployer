"use client";

import { useState } from "react";
import { useParams } from "next/navigation";
import { useQuery, useQueries, useMutation, useQueryClient } from "@tanstack/react-query";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from "@/components/ui/select";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { StatusBadge } from "@/components/StatusBadge";
import { ServiceList } from "@/components/ServiceList";
import { ResourceGauge } from "@/components/ResourceGauge";
import { CodeViewer } from "@/components/CodeViewer";
import { IterationPanel } from "@/components/IterationPanel";
import { BuildLog } from "@/components/BuildLog";
import { DeploymentCard } from "@/components/DeploymentCard";
import { ContainerLog } from "@/components/ContainerLog";
import { LoadingSkeleton } from "@/components/LoadingSkeleton";
import { EmptyState } from "@/components/EmptyState";
import {
  getProject,
  deployProject,
  getGeneration,
  getBuildStatus,
  triggerBuild,
  getDeploymentStatus,
  stopDeployment,
  provisionDatabase,
  getConnectionString,
} from "@/lib/api-client";
import { queryKeys } from "@/lib/query-keys";
import { getActivity, recordBuild, recordDeployment } from "@/lib/activity-store";
import { useDeploymentStatusSocket } from "@/lib/websocket";
import { toast } from "@/lib/toast";
import type { DatabaseType } from "@/lib/api-types";

const DB_TYPES: DatabaseType[] = ["postgresql", "mysql", "redis", "mongodb", "sqlite"];

export default function ProjectDetailPage() {
  const params = useParams<{ id: string }>();
  const projectId = params.id;
  const [tab, setTab] = useState("overview");

  const projectQuery = useQuery({
    queryKey: queryKeys.project(projectId),
    queryFn: () => getProject(projectId),
  });

  if (projectQuery.isLoading) {
    return (
      <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-6 p-6">
        <LoadingSkeleton variant="text" count={2} />
        <LoadingSkeleton variant="card" count={2} />
      </main>
    );
  }

  if (projectQuery.isError) {
    return (
      <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-6 p-6">
        <Alert variant="destructive">
          <AlertTitle>Failed to load project</AlertTitle>
          <AlertDescription className="flex flex-col gap-3">
            <span>{(projectQuery.error as Error).message}</span>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="self-start"
              onClick={() => projectQuery.refetch()}
            >
              Retry
            </Button>
          </AlertDescription>
        </Alert>
      </main>
    );
  }

  const project = projectQuery.data!;
  const activity = getActivity(projectId);

  return (
    <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-6 p-6">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold">{project.name}</h1>
          <p className="font-mono text-xs text-muted-foreground">{project.id}</p>
        </div>
        <StatusBadge status={project.status} />
      </div>

      <Tabs value={tab} onValueChange={(v) => setTab(v as string)}>
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="code">Code</TabsTrigger>
          <TabsTrigger value="builds">Builds</TabsTrigger>
          <TabsTrigger value="deployments">Deployments</TabsTrigger>
          <TabsTrigger value="databases">Databases</TabsTrigger>
          <TabsTrigger value="logs">Logs</TabsTrigger>
        </TabsList>

        <TabsContent value="overview">
          <OverviewTab projectId={projectId} createdAt={project.created_at} services={project.services} />
        </TabsContent>
        <TabsContent value="code">
          <CodeTab projectId={projectId} generationIds={activity.generationIds} />
        </TabsContent>
        <TabsContent value="builds">
          <BuildsTab projectId={projectId} buildIds={activity.buildIds} generationIds={activity.generationIds} />
        </TabsContent>
        <TabsContent value="deployments">
          <DeploymentsTab deploymentIds={activity.deploymentIds} />
        </TabsContent>
        <TabsContent value="databases">
          <DatabasesTab projectId={projectId} services={project.services} />
        </TabsContent>
        <TabsContent value="logs">
          <LogsTab projectId={projectId} buildIds={activity.buildIds} deploymentIds={activity.deploymentIds} />
        </TabsContent>
      </Tabs>
    </main>
  );
}

function OverviewTab({
  projectId,
  createdAt,
  services,
}: {
  projectId: string;
  createdAt: string;
  services: import("@/lib/api-types").ServiceResponse[];
}) {
  const queryClient = useQueryClient();
  const deployMutation = useMutation({
    mutationFn: () => deployProject(projectId),
    onSuccess: (deployment) => {
      recordDeployment(projectId, deployment.id);
      queryClient.invalidateQueries({ queryKey: queryKeys.project(projectId) });
      toast.success("Deployment started.");
    },
    onError: (error: Error) => toast.error(`Deploy failed: ${error.message}`),
  });

  return (
    <div className="flex flex-col gap-6 pt-4">
      <p className="text-sm text-muted-foreground">Created: {new Date(createdAt).toLocaleString()}</p>

      <div className="flex flex-col gap-2">
        <h3 className="text-sm font-medium">Services</h3>
        <ServiceList services={services} />
      </div>

      <div className="flex flex-col gap-2">
        <h3 className="text-sm font-medium">Resource Estimate</h3>
        <ResourceGauge projectId={projectId} />
      </div>

      <Button type="button" onClick={() => deployMutation.mutate()} disabled={deployMutation.isPending} className="self-start">
        {deployMutation.isPending ? "Deploying..." : "Deploy"}
      </Button>
    </div>
  );
}

function CodeTab({ projectId, generationIds }: { projectId: string; generationIds: string[] }) {
  const generationQueries = useQueries({
    queries: generationIds.map((genId) => ({
      queryKey: queryKeys.generation(projectId, genId),
      queryFn: () => getGeneration(projectId, genId),
    })),
  });

  if (generationIds.length === 0) {
    return (
      <div className="pt-4">
        <EmptyState
          title="No generations tracked"
          description="Showing activity from this browser. Full history requires a backend list endpoint (not yet implemented)."
        />
      </div>
    );
  }

  const loaded = generationQueries.filter((q) => q.data).map((q) => q.data!);
  const mostRecent = loaded[loaded.length - 1];

  return (
    <div className="flex flex-col gap-4 pt-4">
      <p className="text-xs text-muted-foreground">
        Showing activity from this browser. Full history requires a backend list endpoint (not yet implemented).
      </p>
      {generationQueries.some((q) => q.isLoading) && <LoadingSkeleton variant="row" count={2} />}
      {mostRecent && (
        <>
          <CodeViewer files={mostRecent.files} />
          <IterationPanel projectId={projectId} generationId={mostRecent.id} />
        </>
      )}
    </div>
  );
}

function BuildsTab({
  projectId,
  buildIds,
  generationIds,
}: {
  projectId: string;
  buildIds: string[];
  generationIds: string[];
}) {
  const queryClient = useQueryClient();
  const [expanded, setExpanded] = useState<string | null>(null);
  const [selectedGeneration, setSelectedGeneration] = useState<string | undefined>(generationIds[0]);

  const buildQueries = useQueries({
    queries: buildIds.map((buildId) => ({
      queryKey: queryKeys.build(projectId, buildId),
      queryFn: () => getBuildStatus(projectId, buildId),
    })),
  });

  const triggerMutation = useMutation({
    mutationFn: (generationId: string) => triggerBuild(projectId, { generation_id: generationId }),
    onSuccess: (build) => {
      recordBuild(projectId, build.id);
      queryClient.invalidateQueries({ queryKey: queryKeys.build(projectId, build.id) });
      toast.success("Build triggered.");
    },
    onError: (error: Error) => toast.error(`Build failed: ${error.message}`),
  });

  return (
    <div className="flex flex-col gap-4 pt-4">
      {generationIds.length > 0 && (
        <div className="flex items-end gap-2">
          <div className="flex flex-col gap-2">
            <span className="text-sm font-medium">Generation</span>
            <Select value={selectedGeneration} onValueChange={(v) => setSelectedGeneration(v as string)}>
              <SelectTrigger>
                <SelectValue placeholder="Select a generation" />
              </SelectTrigger>
              <SelectContent>
                {generationIds.map((genId) => (
                  <SelectItem key={genId} value={genId}>
                    {genId}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <Button
            type="button"
            disabled={!selectedGeneration || triggerMutation.isPending}
            onClick={() => selectedGeneration && triggerMutation.mutate(selectedGeneration)}
          >
            {triggerMutation.isPending ? "Triggering..." : "Trigger build"}
          </Button>
        </div>
      )}

      {buildIds.length === 0 ? (
        <EmptyState
          title="No builds tracked"
          description="Showing activity from this browser. Full history requires a backend list endpoint (not yet implemented)."
        />
      ) : (
        <div className="flex flex-col gap-2">
          {buildIds.map((buildId, i) => {
            const query = buildQueries[i];
            return (
              <div key={buildId} className="rounded-lg border border-border p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs text-muted-foreground">{buildId}</span>
                  {query.data && <StatusBadge status={query.data.status} />}
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setExpanded(expanded === buildId ? null : buildId)}
                  >
                    {expanded === buildId ? "Hide logs" : "View logs"}
                  </Button>
                </div>
                {expanded === buildId && (
                  <div className="mt-3">
                    <BuildLog projectId={projectId} buildId={buildId} />
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

function DeploymentsTab({ deploymentIds }: { deploymentIds: string[] }) {
  const queryClient = useQueryClient();
  const mostRecentId = deploymentIds[deploymentIds.length - 1] ?? null;

  const deploymentQueries = useQueries({
    queries: deploymentIds.map((deploymentId) => ({
      queryKey: queryKeys.deployment(deploymentId),
      queryFn: () => getDeploymentStatus(deploymentId),
    })),
  });

  const { status: liveStatus } = useDeploymentStatusSocket(mostRecentId);

  const stopMutation = useMutation({
    mutationFn: (deploymentId: string) => stopDeployment(deploymentId),
    onSuccess: (deployment) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.deployment(deployment.id) });
      toast.success("Deployment stopped.");
    },
    onError: (error: Error) => toast.error(`Stop failed: ${error.message}`),
  });

  if (deploymentIds.length === 0) {
    return (
      <div className="pt-4">
        <EmptyState
          title="No deployments tracked"
          description="Showing activity from this browser. Full history requires a backend list endpoint (not yet implemented)."
        />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4 pt-4">
      <p className="text-xs text-muted-foreground">
        Showing activity from this browser. Full history requires a backend list endpoint (not yet implemented).
      </p>
      {mostRecentId && liveStatus && (
        <div>
          <h3 className="mb-2 text-sm font-medium">Live status (most recent)</h3>
          <DeploymentCard deployment={liveStatus} onStop={() => stopMutation.mutate(liveStatus.id)} />
        </div>
      )}
      {deploymentIds
        .filter((id) => id !== mostRecentId || !liveStatus)
        .map((deploymentId) => {
          const idx = deploymentIds.indexOf(deploymentId);
          const query = deploymentQueries[idx];
          if (!query.data) return null;
          return (
            <DeploymentCard
              key={deploymentId}
              deployment={query.data}
              onStop={() => stopMutation.mutate(deploymentId)}
            />
          );
        })}
    </div>
  );
}

function DatabasesTab({
  projectId,
  services,
}: {
  projectId: string;
  services: import("@/lib/api-types").ServiceResponse[];
}) {
  const queryClient = useQueryClient();
  const [dbType, setDbType] = useState<DatabaseType>("postgresql");
  const [revealed, setRevealed] = useState<Record<string, string>>({});

  const provisionMutation = useMutation({
    mutationFn: () => provisionDatabase(projectId, { db_type: dbType }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.project(projectId) });
      toast.success("Database provisioned.");
    },
    onError: (error: Error) => toast.error(`Provisioning failed: ${error.message}`),
  });

  async function reveal(serviceId: string) {
    try {
      const res = await getConnectionString(serviceId);
      setRevealed((prev) => ({ ...prev, [serviceId]: res.connection_string }));
    } catch (error) {
      toast.error(`Failed to fetch connection string: ${(error as Error).message}`);
    }
  }

  async function copy(text: string) {
    await navigator.clipboard.writeText(text);
    toast.success("Copied to clipboard.");
  }

  const databases = services.filter((s) => s.type === "database");

  return (
    <div className="flex flex-col gap-6 pt-4">
      <div className="flex items-end gap-2">
        <div className="flex flex-col gap-2">
          <span className="text-sm font-medium">Database type</span>
          <Select value={dbType} onValueChange={(v) => setDbType(v as DatabaseType)}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {DB_TYPES.map((type) => (
                <SelectItem key={type} value={type}>
                  {type}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <Button type="button" onClick={() => provisionMutation.mutate()} disabled={provisionMutation.isPending}>
          {provisionMutation.isPending ? "Provisioning..." : "Provision"}
        </Button>
      </div>

      <ServiceList services={services} filterType="database" />

      {databases.length > 0 && (
        <div className="flex flex-col gap-3">
          <Alert variant="destructive">
            <AlertTitle>Unauthenticated connection strings</AlertTitle>
            <AlertDescription>
              Unauthenticated, password-bearing connection string. Do not expose this endpoint publicly before
              authentication is added (Phase 8).
            </AlertDescription>
          </Alert>
          {databases.map((service) => (
            <div key={service.id} className="flex flex-col gap-2 rounded-lg border border-border p-3">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium">{service.name}</span>
                <Button type="button" variant="outline" size="sm" onClick={() => reveal(service.id)}>
                  Reveal connection string
                </Button>
              </div>
              {revealed[service.id] && (
                <div className="flex items-center gap-2">
                  <code className="flex-1 truncate rounded bg-muted px-2 py-1 text-xs">{revealed[service.id]}</code>
                  <Button type="button" variant="ghost" size="sm" onClick={() => copy(revealed[service.id])}>
                    Copy
                  </Button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function LogsTab({
  projectId,
  buildIds,
  deploymentIds,
}: {
  projectId: string;
  buildIds: string[];
  deploymentIds: string[];
}) {
  const mostRecentBuildId = buildIds[buildIds.length - 1] ?? null;
  const mostRecentDeploymentId = deploymentIds[deploymentIds.length - 1] ?? null;

  const deploymentQuery = useQuery({
    queryKey: queryKeys.deployment(mostRecentDeploymentId ?? ""),
    queryFn: () => getDeploymentStatus(mostRecentDeploymentId!),
    enabled: !!mostRecentDeploymentId,
  });

  if (!mostRecentBuildId && !mostRecentDeploymentId) {
    return (
      <div className="pt-4">
        <EmptyState title="No logs yet" description="Trigger a build or deployment to see logs here." />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6 pt-4">
      {mostRecentBuildId && (
        <div>
          <h3 className="mb-2 text-sm font-medium">Most recent build logs</h3>
          <BuildLog key={mostRecentBuildId} projectId={projectId} buildId={mostRecentBuildId} />
        </div>
      )}
      {mostRecentDeploymentId && deploymentQuery.data && (
        <div>
          <h3 className="mb-2 text-sm font-medium">Most recent deployment containers</h3>
          <ContainerLog containerRefs={deploymentQuery.data.container_refs} />
        </div>
      )}
    </div>
  );
}
