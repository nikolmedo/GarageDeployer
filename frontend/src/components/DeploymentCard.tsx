import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/StatusBadge";
import type { DeploymentResponse } from "@/lib/api-types";

interface DeploymentCardProps {
  deployment: DeploymentResponse;
  onStop?: () => void;
}

const TERMINAL_STATUSES = new Set(["failed", "stopped"]);

export function DeploymentCard({ deployment, onStop }: DeploymentCardProps) {
  const containerEntries = Object.entries(deployment.container_refs);
  const canStop = onStop && !TERMINAL_STATUSES.has(deployment.status);

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between gap-2">
          <CardTitle>{deployment.name}</CardTitle>
          <StatusBadge status={deployment.status} />
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {containerEntries.length === 0 ? (
          <p className="text-sm text-muted-foreground">No containers yet.</p>
        ) : (
          <table className="w-full text-sm">
            <tbody>
              {containerEntries.map(([service, containerId]) => (
                <tr key={service} className="border-b border-border last:border-0">
                  <td className="py-1 pr-2 font-medium">{service}</td>
                  <td className="py-1 font-mono text-xs text-muted-foreground">{containerId}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {canStop && (
          <Button type="button" variant="destructive" size="sm" onClick={onStop} className="self-start">
            Stop
          </Button>
        )}
      </CardContent>
    </Card>
  );
}
