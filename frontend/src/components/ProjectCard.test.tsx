import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { ProjectCard } from "./ProjectCard";
import type { ProjectResponse } from "@/lib/api-types";

const mockProject: ProjectResponse = {
  id: "11111111-1111-1111-1111-111111111111",
  name: "test-project",
  status: "deployed",
  created_at: "2026-01-01T00:00:00Z",
  services: [
    {
      id: "22222222-2222-2222-2222-222222222222",
      name: "app",
      type: "web_app",
      db_type: null,
      port_mapping: {},
      env_vars: {},
    },
  ],
};

describe("ProjectCard", () => {
  it("renders the project name and status", () => {
    render(<ProjectCard project={mockProject} />);
    expect(screen.getByText("test-project")).toBeInTheDocument();
    expect(screen.getByText("deployed")).toBeInTheDocument();
  });

  it("links to the project detail page", () => {
    render(<ProjectCard project={mockProject} />);
    const link = screen.getByRole("link");
    expect(link).toHaveAttribute("href", `/projects/${mockProject.id}`);
  });
});
