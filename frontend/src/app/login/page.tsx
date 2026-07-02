"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { setApiKey } from "@/lib/api-client";
import { toast } from "@/lib/toast";

/**
 * Minimal API-key entry screen. This is a convenience layer over localStorage, NOT a
 * real session boundary: there is no route guarding, cookie, or logout flow. The key
 * is attached as `Authorization: Bearer` by the API client on subsequent requests.
 */
export default function LoginPage() {
  const router = useRouter();
  const [value, setValue] = useState("");

  function handleSave() {
    setApiKey(value.trim());
    toast.success("API key saved.");
    router.push("/");
  }

  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col gap-6 p-6">
      <h1 className="text-2xl font-semibold">Sign in</h1>
      <p className="text-sm text-muted-foreground">
        Enter your GarageDeployer API key. Leave blank if the server has authentication
        disabled.
      </p>

      <div className="flex flex-col gap-2">
        <Label htmlFor="api-key">API key</Label>
        <Input
          id="api-key"
          type="password"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="paste your API key"
        />
      </div>

      <Button type="button" onClick={handleSave}>
        Save
      </Button>
    </main>
  );
}
