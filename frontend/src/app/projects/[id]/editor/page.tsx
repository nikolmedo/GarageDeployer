"use client";

import { Suspense } from "react";
import { useParams, useSearchParams } from "next/navigation";
import { EditorShell } from "@/components/editor/EditorShell";

// useSearchParams requires a Suspense boundary during prerendering, so the
// param reading lives in an inner component.
function EditorPageInner() {
  const params = useParams<{ id: string }>();
  const searchParams = useSearchParams();
  const generationId = searchParams.get("generation");

  return (
    <EditorShell
      // Remount when the streamed generation changes so WS state resets.
      key={generationId ?? "none"}
      projectId={params.id}
      generationId={generationId}
    />
  );
}

export default function EditorPage() {
  return (
    <main className="flex h-dvh w-full flex-col overflow-hidden">
      <Suspense fallback={<p className="p-4 text-sm text-muted-foreground">Loading editor...</p>}>
        <EditorPageInner />
      </Suspense>
    </main>
  );
}
