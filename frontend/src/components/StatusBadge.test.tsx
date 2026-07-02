import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { StatusBadge } from "./StatusBadge";

describe("StatusBadge", () => {
  it.each([
    // ProjectStatus
    ["draft", "neutral"],
    ["generating", "warning"],
    ["building", "warning"],
    ["deployed", "success"],
    ["failed", "danger"],
    ["stopped", "neutral"],
    // GenerationStatus
    ["pending", "warning"],
    ["completed", "success"],
    // BuildStatus
    ["queued", "warning"],
    ["success", "success"],
    // DeploymentStatus
    ["in_progress", "warning"],
    ["running", "success"],
  ])("renders status text for %s", (status) => {
    render(<StatusBadge status={status} />);
    expect(screen.getByText(status)).toBeInTheDocument();
  });

  it("applies the success variant classes for a success-bucket status", () => {
    render(<StatusBadge status="deployed" />);
    const badge = screen.getByText("deployed");
    expect(badge.className).toContain("status-success");
  });

  it("applies the danger variant classes for a failed status", () => {
    render(<StatusBadge status="failed" />);
    const badge = screen.getByText("failed");
    expect(badge.className).toContain("status-danger");
  });
});
