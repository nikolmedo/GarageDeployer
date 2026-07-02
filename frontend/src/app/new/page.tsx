"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { PromptInput } from "@/components/PromptInput";
import { GenerationProgress } from "@/components/GenerationProgress";
import { createProject, triggerGeneration } from "@/lib/api-client";
import { recordGeneration } from "@/lib/activity-store";
import { toast } from "@/lib/toast";

export default function NewAppPage() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [prompt, setPrompt] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit() {
    if (name.trim().length === 0 || prompt.trim().length === 0) {
      toast.error("Name and prompt are required.");
      return;
    }
    setIsSubmitting(true);
    try {
      const project = await createProject({ name, services: [{ name: "app", type: "web_app" }] });
      const fullPrompt = description ? `${description}\n\n${prompt}` : prompt;
      const generation = await triggerGeneration(project.id, { prompt: fullPrompt, app_type: "web_app" });
      recordGeneration(project.id, generation.id);
      toast.success("Project created and code generated.");
      router.push(`/projects/${project.id}`);
    } catch (error) {
      toast.error(`Failed to create app: ${(error as Error).message}`);
      setIsSubmitting(false);
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-6 p-6">
      <h1 className="text-2xl font-semibold">New App</h1>

      <div className="flex flex-col gap-2">
        <Label htmlFor="name">Name</Label>
        <Input
          id="name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="my-app"
          disabled={isSubmitting}
        />
      </div>

      <div className="flex flex-col gap-2">
        <Label htmlFor="description">Description (optional)</Label>
        <Textarea
          id="description"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="A short summary of what this app does..."
          disabled={isSubmitting}
          rows={3}
        />
      </div>

      <div className="flex flex-col gap-2">
        <Label>Prompt</Label>
        <PromptInput
          value={prompt}
          onChange={setPrompt}
          placeholder="Describe the app you want to build in detail..."
          disabled={isSubmitting}
        />
      </div>

      <GenerationProgress active={isSubmitting} label="Creating project and generating code..." />

      <Button type="button" onClick={handleSubmit} disabled={isSubmitting}>
        {isSubmitting ? "Generating..." : "Create App"}
      </Button>
    </main>
  );
}
