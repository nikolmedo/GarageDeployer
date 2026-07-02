"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { listProjects } from "@/lib/api-client";
import { queryKeys } from "@/lib/query-keys";
import { ProjectCard } from "@/components/ProjectCard";
import { LoadingSkeleton } from "@/components/LoadingSkeleton";
import { EmptyState } from "@/components/EmptyState";
import { Button } from "@/components/ui/button";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";

export default function Home() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: queryKeys.projects,
    queryFn: listProjects,
  });

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-6 p-6">
      <div className="flex items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold">Dashboard</h1>
        <Button render={<Link href="/new">New App</Link>} />
      </div>

      {isLoading && <LoadingSkeleton variant="card" count={3} />}

      {isError && (
        <Alert variant="destructive">
          <AlertTitle>Failed to load projects</AlertTitle>
          <AlertDescription className="flex flex-col gap-3">
            <span>{(error as Error).message}</span>
            <Button type="button" variant="outline" size="sm" className="self-start" onClick={() => refetch()}>
              Retry
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {!isLoading && !isError && data && data.length === 0 && (
        <EmptyState
          title="No projects yet"
          description="Create your first app from a natural-language prompt."
          action={<Button render={<Link href="/new">New App</Link>} />}
        />
      )}

      {!isLoading && !isError && data && data.length > 0 && (
        <>
          <StatsLine projects={data} />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {data.map((project) => (
              <ProjectCard key={project.id} project={project} />
            ))}
          </div>
        </>
      )}
    </main>
  );
}

function StatsLine({ projects }: { projects: { status: string }[] }) {
  const counts = projects.reduce<Record<string, number>>((acc, p) => {
    acc[p.status] = (acc[p.status] ?? 0) + 1;
    return acc;
  }, {});

  return (
    <p className="text-sm text-muted-foreground">
      {projects.length} project{projects.length === 1 ? "" : "s"} —{" "}
      {Object.entries(counts)
        .map(([status, count]) => `${count} ${status}`)
        .join(", ")}
    </p>
  );
}
