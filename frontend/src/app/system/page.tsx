"use client";

import { useQuery } from "@tanstack/react-query";
import { listImages, listContainers } from "@/lib/api-client";
import { queryKeys } from "@/lib/query-keys";
import { LoadingSkeleton } from "@/components/LoadingSkeleton";
import { EmptyState } from "@/components/EmptyState";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";

export default function SystemPage() {
  const imagesQuery = useQuery({ queryKey: queryKeys.images, queryFn: listImages });
  const containersQuery = useQuery({ queryKey: queryKeys.containers, queryFn: listContainers });

  return (
    <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-8 p-6">
      <h1 className="text-2xl font-semibold">System</h1>

      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-medium">Docker Images</h2>
        {imagesQuery.isLoading && <LoadingSkeleton variant="row" count={3} />}
        {imagesQuery.isError && (
          <Alert variant="destructive">
            <AlertTitle>Failed to load images</AlertTitle>
            <AlertDescription>{(imagesQuery.error as Error).message}</AlertDescription>
          </Alert>
        )}
        {imagesQuery.data && imagesQuery.data.length === 0 && (
          <EmptyState title="No images" description="No Docker images found on this host." />
        )}
        {imagesQuery.data && imagesQuery.data.length > 0 && (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted-foreground">
                <th className="py-1 pr-2 font-medium">ID</th>
                <th className="py-1 font-medium">Tags</th>
              </tr>
            </thead>
            <tbody>
              {imagesQuery.data.map((image) => (
                <tr key={image.id} className="border-b border-border last:border-0">
                  <td className="py-1 pr-2 font-mono text-xs text-muted-foreground">{image.id}</td>
                  <td className="py-1">{image.tags.join(", ") || "<none>"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-medium">Containers</h2>
        {containersQuery.isLoading && <LoadingSkeleton variant="row" count={3} />}
        {containersQuery.isError && (
          <Alert variant="destructive">
            <AlertTitle>Failed to load containers</AlertTitle>
            <AlertDescription>{(containersQuery.error as Error).message}</AlertDescription>
          </Alert>
        )}
        {containersQuery.data && containersQuery.data.length === 0 && (
          <EmptyState title="No containers" description="No Docker containers found on this host." />
        )}
        {containersQuery.data && containersQuery.data.length > 0 && (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted-foreground">
                <th className="py-1 pr-2 font-medium">Name</th>
                <th className="py-1 pr-2 font-medium">ID</th>
                <th className="py-1 font-medium">Status</th>
              </tr>
            </thead>
            <tbody>
              {containersQuery.data.map((container) => (
                <tr key={container.id} className="border-b border-border last:border-0">
                  <td className="py-1 pr-2">{container.name}</td>
                  <td className="py-1 pr-2 font-mono text-xs text-muted-foreground">{container.id}</td>
                  <td className="py-1">{container.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </main>
  );
}
