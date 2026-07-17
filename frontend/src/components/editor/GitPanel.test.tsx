import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { GitPanel } from "./GitPanel";
import { getGitStatus, getGitDiff, commitChanges, listCommits } from "@/lib/api-client";
import type { GitStatusResponse, CommitInfo } from "@/lib/api-types";

vi.mock("@/lib/api-client");

const mockedGetGitStatus = vi.mocked(getGitStatus);
const mockedGetGitDiff = vi.mocked(getGitDiff);
const mockedCommitChanges = vi.mocked(commitChanges);
const mockedListCommits = vi.mocked(listCommits);

const dirtyStatus: GitStatusResponse = {
  initialized: true,
  branch: "master",
  clean: false,
  changes: [
    { path: "src/app.py", state: "modified" },
    { path: "new.txt", state: "untracked" },
  ],
};

const commit: CommitInfo = {
  sha: "abcdef1234567890",
  message: "feat: initial",
  author: "GarageDeployer",
  timestamp: new Date().toISOString(),
};

function renderPanel() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const invalidateSpy = vi.spyOn(client, "invalidateQueries");
  render(
    <QueryClientProvider client={client}>
      <GitPanel projectId="p1" />
    </QueryClientProvider>,
  );
  return { client, invalidateSpy };
}

describe("GitPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedListCommits.mockResolvedValue([commit]);
  });

  it("renders the branch, changes with state badges, and history", async () => {
    mockedGetGitStatus.mockResolvedValue(dirtyStatus);
    renderPanel();

    await waitFor(() => expect(screen.getByText("master")).toBeInTheDocument());
    expect(screen.getByText("src/app.py")).toBeInTheDocument();
    expect(screen.getByText("M")).toBeInTheDocument();
    expect(screen.getByText("U")).toBeInTheDocument();
    // The history query only starts after status resolves (second async hop).
    expect(await screen.findByText("feat: initial")).toBeInTheDocument();
    expect(screen.getByText(/abcdef1/)).toBeInTheDocument();
  });

  it("commits with the typed message and invalidates git queries", async () => {
    const user = userEvent.setup();
    mockedGetGitStatus.mockResolvedValue(dirtyStatus);
    mockedCommitChanges.mockResolvedValue(commit);
    const { invalidateSpy } = renderPanel();

    await waitFor(() => expect(screen.getByText("src/app.py")).toBeInTheDocument());
    await user.type(screen.getByPlaceholderText("Commit message..."), "my commit");
    await user.click(screen.getByRole("button", { name: "Commit" }));

    await waitFor(() =>
      expect(mockedCommitChanges).toHaveBeenCalledWith("p1", { message: "my commit" }),
    );
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projects", "p1", "git", "status"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projects", "p1", "git", "log"] });
  });

  it("disables the commit button when the working tree is clean", async () => {
    mockedGetGitStatus.mockResolvedValue({ ...dirtyStatus, clean: true, changes: [] });
    renderPanel();

    await waitFor(() => expect(screen.getByText("Working tree clean.")).toBeInTheDocument());
    expect(screen.getByRole("button", { name: "Commit" })).toBeDisabled();
  });

  it("shows a diff when a change is clicked", async () => {
    const user = userEvent.setup();
    mockedGetGitStatus.mockResolvedValue(dirtyStatus);
    mockedGetGitDiff.mockResolvedValue({ diff: "+added line\n-removed line" });
    renderPanel();

    await waitFor(() => expect(screen.getByText("src/app.py")).toBeInTheDocument());
    await user.click(screen.getByText("src/app.py"));

    await waitFor(() => expect(screen.getByText("+added line")).toBeInTheDocument());
    expect(mockedGetGitDiff).toHaveBeenCalledWith("p1", "src/app.py");
  });

  it("shows a friendly message when git is unavailable (503)", async () => {
    mockedGetGitStatus.mockRejectedValue(
      new Error("GET /projects/p1/git/status -> 503: git is not installed"),
    );
    renderPanel();

    await waitFor(() =>
      expect(screen.getByText(/Git is not installed on the host/)).toBeInTheDocument(),
    );
  });

  it("explains init-on-first-commit for uninitialized repos", async () => {
    mockedGetGitStatus.mockResolvedValue({
      initialized: false,
      branch: "",
      clean: false,
      changes: [{ path: "a.txt", state: "untracked" }],
    });
    renderPanel();

    await waitFor(() =>
      expect(screen.getByText(/initialized with your first commit/)).toBeInTheDocument(),
    );
    expect(mockedListCommits).not.toHaveBeenCalled();
  });
});
