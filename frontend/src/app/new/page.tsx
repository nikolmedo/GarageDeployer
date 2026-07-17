"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { PromptInput } from "@/components/PromptInput";
import { createProject, triggerGeneration, importProject } from "@/lib/api-client";
import { toast } from "@/lib/toast";

export default function NewAppPage() {
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-6 p-6">
      <h1 className="text-2xl font-semibold">New App</h1>

      <Tabs defaultValue="generate">
        <TabsList>
          <TabsTrigger value="generate">Generate with AI</TabsTrigger>
          <TabsTrigger value="import">Import from Git</TabsTrigger>
        </TabsList>
        <TabsContent value="generate">
          <GenerateForm />
        </TabsContent>
        <TabsContent value="import">
          <ImportForm />
        </TabsContent>
      </Tabs>
    </main>
  );
}

function GenerateForm() {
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
      // Generation now runs in the background (202): jump straight to the
      // editor, which tails the live stream for this generation.
      const generation = await triggerGeneration(project.id, { prompt: fullPrompt, app_type: "web_app" });
      toast.success("Project created — generation started.");
      router.push(`/projects/${project.id}/editor?generation=${generation.id}`);
    } catch (error) {
      toast.error(`Failed to create app: ${(error as Error).message}`);
      setIsSubmitting(false);
    }
  }

  return (
    <div className="flex flex-col gap-6 pt-4">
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

      <Button type="button" onClick={handleSubmit} disabled={isSubmitting}>
        {isSubmitting ? "Starting generation..." : "Create App"}
      </Button>
    </div>
  );
}

function ImportForm() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [gitUrl, setGitUrl] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit() {
    if (name.trim().length === 0 || gitUrl.trim().length === 0) {
      toast.error("Name and git URL are required.");
      return;
    }
    // Backend only accepts https:// clone URLs (argument-injection guard).
    if (!/^https:\/\/.+/.test(gitUrl.trim())) {
      toast.error("Git URL must start with https://");
      return;
    }
    setIsSubmitting(true);
    try {
      const project = await importProject({ name: name.trim(), git_url: gitUrl.trim() });
      toast.success("Repository imported.");
      router.push(`/projects/${project.id}/editor`);
    } catch (error) {
      toast.error(`Failed to import: ${(error as Error).message}`);
      setIsSubmitting(false);
    }
  }

  return (
    <div className="flex flex-col gap-6 pt-4">
      <div className="flex flex-col gap-2">
        <Label htmlFor="import-name">Name</Label>
        <Input
          id="import-name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="my-app"
          disabled={isSubmitting}
        />
      </div>

      <div className="flex flex-col gap-2">
        <Label htmlFor="import-url">Git URL</Label>
        <Input
          id="import-url"
          value={gitUrl}
          onChange={(e) => setGitUrl(e.target.value)}
          placeholder="https://github.com/user/repo.git"
          disabled={isSubmitting}
        />
        <p className="text-xs text-muted-foreground">
          Public https URLs only. The repository is cloned into the project workspace.
        </p>
      </div>

      <Button type="button" onClick={handleSubmit} disabled={isSubmitting}>
        {isSubmitting ? "Importing..." : "Import"}
      </Button>
    </div>
  );
}
