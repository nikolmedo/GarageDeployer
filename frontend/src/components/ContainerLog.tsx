interface ContainerLogProps {
  containerRefs: Record<string, string>;
}

export function ContainerLog({ containerRefs }: ContainerLogProps) {
  const entries = Object.entries(containerRefs);

  return (
    <div className="flex flex-col gap-2">
      {entries.length === 0 ? (
        <p className="text-sm text-muted-foreground">No containers to show.</p>
      ) : (
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted-foreground">
              <th className="py-1 pr-2 font-medium">Service</th>
              <th className="py-1 font-medium">Container ID</th>
            </tr>
          </thead>
          <tbody>
            {entries.map(([service, containerId]) => (
              <tr key={service} className="border-b border-border last:border-0">
                <td className="py-1 pr-2 font-medium">{service}</td>
                <td className="py-1 font-mono text-xs text-muted-foreground">{containerId}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="text-xs text-muted-foreground">
        This is a status snapshot, not a live log stream (no such endpoint exists).
      </p>
    </div>
  );
}
