"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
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
  listGenerations,
  listBuilds,
  listDeployments,
  triggerBuild,
  stopDeployment,
  provisionDatabase,
  deprovisionDatabase,
  getConnectionString,
} from "@/lib/api-client";
import { queryKeys } from "@/lib/query-keys";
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
          <CodeTab projectId={projectId} />
        </TabsContent>
        <TabsContent value="builds">
          <BuildsTab projectId={projectId} />
        </TabsContent>
        <TabsContent value="deployments">
          <DeploymentsTab projectId={projectId} />
        </TabsContent>
        <TabsContent value="databases">
          <DatabasesTab projectId={projectId} services={project.services} />
        </TabsContent>
        <TabsContent value="logs">
          <LogsTab projectId={projectId} />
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
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.project(projectId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.deployments(projectId) });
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

function CodeTab({ projectId }: { projectId: string }) {
  const generationsQuery = useQuery({
    queryKey: queryKeys.generations(projectId),
    queryFn: () => listGenerations(projectId),
  });

  if (generationsQuery.isLoading) {
    return (
      <div className="pt-4">
        <LoadingSkeleton variant="row" count={2} />
      </div>
    );
  }

  const generations = generationsQuery.data ?? [];
  if (generations.length === 0) {
    // Imported projects have workspace files but no generations, so the
    // editor link stays available here too.
    return (
      <div className="flex flex-col gap-4 pt-4">
        <Button className="self-start" render={<Link href={`/projects/${projectId}/editor`}>Open in Editor</Link>} />
        <EmptyState
          title="No generations yet"
          description="Generate code for this project from the New App page, import a repository, or use the API."
        />
      </div>
    );
  }

  const mostRecent = generations[generations.length - 1];

  return (
    <div className="flex flex-col gap-4 pt-4">
      <Button className="self-start" render={<Link href={`/projects/${projectId}/editor`}>Open in Editor</Link>} />
      <CodeViewer files={mostRecent.files} />
      <IterationPanel projectId={projectId} generationId={mostRecent.id} />
    </div>
  );
}

function BuildsTab({ projectId }: { projectId: string }) {
  const queryClient = useQueryClient();
  const [expanded, setExpanded] = useState<string | null>(null);
  const [selectedGeneration, setSelectedGeneration] = useState<string | undefined>(undefined);

  const generationsQuery = useQuery({
    queryKey: queryKeys.generations(projectId),
    queryFn: () => listGenerations(projectId),
  });
  const buildsQuery = useQuery({
    queryKey: queryKeys.builds(projectId),
    queryFn: () => listBuilds(projectId),
  });

  const generations = generationsQuery.data ?? [];
  const builds = buildsQuery.data ?? [];

  const triggerMutation = useMutation({
    mutationFn: (generationId: string) => triggerBuild(projectId, { generation_id: generationId }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.builds(projectId) });
      toast.success("Build triggered.");
    },
    onError: (error: Error) => toast.error(`Build failed: ${error.message}`),
  });

  return (
    <div className="flex flex-col gap-4 pt-4">
      {generations.length > 0 && (
        <div className="flex items-end gap-2">
          <div className="flex flex-col gap-2">
            <span className="text-sm font-medium">Generation</span>
            <Select value={selectedGeneration} onValueChange={(v) => setSelectedGeneration(v as string)}>
              <SelectTrigger>
                <SelectValue placeholder="Select a generation" />
              </SelectTrigger>
              <SelectContent>
                {generations.map((generation) => (
                  <SelectItem key={generation.id} value={generation.id}>
                    {generation.name || generation.id}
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

      {buildsQuery.isLoading ? (
        <LoadingSkeleton variant="row" count={2} />
      ) : builds.length === 0 ? (
        <EmptyState title="No builds yet" description="Trigger a build from a completed generation." />
      ) : (
        <div className="flex flex-col gap-2">
          {builds.map((build) => (
            <div key={build.id} className="rounded-lg border border-border p-3">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-xs text-muted-foreground">{build.id}</span>
                <StatusBadge status={build.status} />
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setExpanded(expanded === build.id ? null : build.id)}
                >
                  {expanded === build.id ? "Hide logs" : "View logs"}
                </Button>
              </div>
              {expanded === build.id && (
                <div className="mt-3">
                  <BuildLog projectId={projectId} buildId={build.id} />
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function DeploymentsTab({ projectId }: { projectId: string }) {
  const queryClient = useQueryClient();

  const deploymentsQuery = useQuery({
    queryKey: queryKeys.deployments(projectId),
    queryFn: () => listDeployments(projectId),
  });

  const deployments = deploymentsQuery.data ?? [];
  // The backend persists at most one deployment per project (the current one).
  const current = deployments[deployments.length - 1] ?? null;

  const { status: liveStatus } = useDeploymentStatusSocket(current?.id ?? null);

  const stopMutation = useMutation({
    mutationFn: (deploymentId: string) => stopDeployment(deploymentId),
    onSuccess: (deployment) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.deployment(deployment.id) });
      queryClient.invalidateQueries({ queryKey: queryKeys.deployments(projectId) });
      toast.success("Deployment stopped.");
    },
    onError: (error: Error) => toast.error(`Stop failed: ${error.message}`),
  });

  if (deploymentsQuery.isLoading) {
    return (
      <div className="pt-4">
        <LoadingSkeleton variant="card" count={1} />
      </div>
    );
  }

  if (!current) {
    return (
      <div className="pt-4">
        <EmptyState title="No deployment yet" description="Deploy the project from the Overview tab." />
      </div>
    );
  }

  const deployment = liveStatus ?? current;

  return (
    <div className="flex flex-col gap-4 pt-4">
      <div>
        <h3 className="mb-2 text-sm font-medium">Current deployment</h3>
        <DeploymentCard deployment={deployment} onStop={() => stopMutation.mutate(deployment.id)} />
      </div>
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

  const deprovisionMutation = useMutation({
    mutationFn: (dbId: string) => deprovisionDatabase(dbId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.project(projectId) });
      toast.success("Database removed.");
    },
    onError: (error: Error) => toast.error(`Removal failed: ${error.message}`),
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
                <div className="flex items-center gap-2">
                  <Button type="button" variant="outline" size="sm" onClick={() => reveal(service.id)}>
                    Reveal connection string
                  </Button>
                  <Button
                    type="button"
                    variant="destructive"
                    size="sm"
                    disabled={deprovisionMutation.isPending}
                    onClick={() => deprovisionMutation.mutate(service.id)}
                  >
                    Remove
                  </Button>
                </div>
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

function LogsTab({ projectId }: { projectId: string }) {
  const buildsQuery = useQuery({
    queryKey: queryKeys.builds(projectId),
    queryFn: () => listBuilds(projectId),
  });
  const deploymentsQuery = useQuery({
    queryKey: queryKeys.deployments(projectId),
    queryFn: () => listDeployments(projectId),
  });

  const builds = buildsQuery.data ?? [];
  const deployments = deploymentsQuery.data ?? [];
  const mostRecentBuild = builds[builds.length - 1] ?? null;
  const currentDeployment = deployments[deployments.length - 1] ?? null;

  if (buildsQuery.isLoading || deploymentsQuery.isLoading) {
    return (
      <div className="pt-4">
        <LoadingSkeleton variant="row" count={2} />
      </div>
    );
  }

  if (!mostRecentBuild && !currentDeployment) {
    return (
      <div className="pt-4">
        <EmptyState title="No logs yet" description="Trigger a build or deployment to see logs here." />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6 pt-4">
      {mostRecentBuild && (
        <div>
          <h3 className="mb-2 text-sm font-medium">Most recent build logs</h3>
          <BuildLog key={mostRecentBuild.id} projectId={projectId} buildId={mostRecentBuild.id} />
        </div>
      )}
      {currentDeployment && (
        <div>
          <h3 className="mb-2 text-sm font-medium">Current deployment containers</h3>
          <ContainerLog containerRefs={currentDeployment.container_refs} />
        </div>
      )}
    </div>
  );
}
