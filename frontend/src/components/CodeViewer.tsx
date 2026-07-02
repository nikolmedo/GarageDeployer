import { ScrollArea } from "@/components/ui/scroll-area";

interface CodeViewerProps {
  files: string[];
}

export function CodeViewer({ files }: CodeViewerProps) {
  return (
    <div className="flex flex-col gap-2">
      <ScrollArea className="h-64 rounded-lg border border-border p-3">
        {files.length === 0 ? (
          <p className="text-sm text-muted-foreground">No files yet.</p>
        ) : (
          <ul className="flex flex-col gap-1 font-mono text-sm">
            {files.map((file) => (
              <li key={file}>{file}</li>
            ))}
          </ul>
        )}
      </ScrollArea>
      <p className="text-xs text-muted-foreground">
        Showing generated file names. Full source view requires a backend endpoint exposing
        file contents (not available yet).
      </p>
    </div>
  );
}
