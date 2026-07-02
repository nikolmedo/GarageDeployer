"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";
import { iterateGeneration } from "@/lib/api-client";
import { toast } from "@/lib/toast";
import type { GenerationResponse } from "@/lib/api-types";
import { queryKeys } from "@/lib/query-keys";

interface IterationPanelProps {
  projectId: string;
  generationId: string;
  onIterated?: (g: GenerationResponse) => void;
}

export function IterationPanel({ projectId, generationId, onIterated }: IterationPanelProps) {
  const [feedback, setFeedback] = useState("");
  const queryClient = useQueryClient();

  const mutation = useMutation({
    mutationFn: (feedback: string) => iterateGeneration(projectId, generationId, { feedback }),
    onSuccess: (generation) => {
      toast.success("Generation updated from your feedback.");
      queryClient.invalidateQueries({ queryKey: queryKeys.generation(projectId, generationId) });
      setFeedback("");
      onIterated?.(generation);
    },
    onError: (error: Error) => {
      toast.error(`Failed to iterate: ${error.message}`);
    },
  });

  return (
    <div className="flex flex-col gap-2">
      <Textarea
        value={feedback}
        onChange={(e) => setFeedback(e.target.value)}
        placeholder="Describe what should change..."
        disabled={mutation.isPending}
        rows={3}
      />
      <Button
        type="button"
        onClick={() => mutation.mutate(feedback)}
        disabled={mutation.isPending || feedback.trim().length === 0}
      >
        {mutation.isPending ? "Submitting..." : "Submit feedback"}
      </Button>
    </div>
  );
}
