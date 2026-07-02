import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import Home from "./page";
import { listProjects } from "@/lib/api-client";
import type { ProjectResponse } from "@/lib/api-types";

vi.mock("@/lib/api-client");

const mockedListProjects = vi.mocked(listProjects);

function renderWithClient() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <Home />
    </QueryClientProvider>
  );
}

const project = (overrides: Partial<ProjectResponse> = {}): ProjectResponse => ({
  id: crypto.randomUUID(),
  name: "test-project",
  status: "draft",
  created_at: "2026-01-01T00:00:00Z",
  services: [],
  ...overrides,
});

describe("Home (Dashboard)", () => {
  it("shows an empty state with a New App CTA when there are no projects", async () => {
    mockedListProjects.mockResolvedValueOnce([]);
    renderWithClient();

    await waitFor(() => expect(screen.getByText("No projects yet")).toBeInTheDocument());
    expect(screen.getAllByRole("link", { name: "New App" }).length).toBeGreaterThan(0);
  });

  it("renders a project card per project returned by the API", async () => {
    mockedListProjects.mockResolvedValueOnce([
      project({ name: "alpha" }),
      project({ name: "beta" }),
    ]);
    renderWithClient();

    await waitFor(() => expect(screen.getByText("alpha")).toBeInTheDocument());
    expect(screen.getByText("beta")).toBeInTheDocument();
  });
});
