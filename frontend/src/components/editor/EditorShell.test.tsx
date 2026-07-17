import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { EditorShell } from "./EditorShell";
import { listProjectFiles, getProjectFile, saveProjectFile, getGitStatus, listCommits } from "@/lib/api-client";

vi.mock("@/lib/api-client");

// Monaco cannot run in jsdom: replace the editor with a plain textarea that
// forwards value/onChange, and stub the loader/monaco modules MonacoLoader uses.
vi.mock("monaco-editor", () => ({}));
vi.mock("@monaco-editor/react", () => ({
  __esModule: true,
  loader: { config: vi.fn() },
  default: ({
    value,
    onChange,
    options,
  }: {
    value?: string;
    onChange?: (v: string | undefined) => void;
    options?: { readOnly?: boolean };
  }) => (
    <textarea
      aria-label="code editor"
      value={value}
      readOnly={options?.readOnly}
      onChange={(e) => onChange?.(e.target.value)}
    />
  ),
}));

const mockedListProjectFiles = vi.mocked(listProjectFiles);
const mockedGetProjectFile = vi.mocked(getProjectFile);
const mockedSaveProjectFile = vi.mocked(saveProjectFile);
const mockedGetGitStatus = vi.mocked(getGitStatus);
const mockedListCommits = vi.mocked(listCommits);

function renderShell() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const invalidateSpy = vi.spyOn(client, "invalidateQueries");
  render(
    <QueryClientProvider client={client}>
      <EditorShell projectId="p1" generationId={null} />
    </QueryClientProvider>,
  );
  return { client, invalidateSpy };
}

describe("EditorShell", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedListProjectFiles.mockResolvedValue({
      files: [
        { path: "src/app.py", size: 12 },
        { path: "README.md", size: 5 },
      ],
    });
    mockedGetProjectFile.mockResolvedValue({ path: "src/app.py", content: "print('hi')" });
    mockedSaveProjectFile.mockResolvedValue(undefined);
    mockedGetGitStatus.mockResolvedValue({ initialized: true, branch: "master", clean: true, changes: [] });
    mockedListCommits.mockResolvedValue([]);
  });

  it("opens a file from the tree and shows its content", async () => {
    renderShell();

    fireEvent.click(await screen.findByRole("treeitem", { name: "app.py" }));

    const editor = await screen.findByLabelText("code editor");
    await waitFor(() => expect(editor).toHaveValue("print('hi')"));
    expect(mockedGetProjectFile).toHaveBeenCalledWith("p1", "src/app.py");
  });

  it("marks the file dirty on edit and saves it with Ctrl+S", async () => {
    const { invalidateSpy } = renderShell();

    fireEvent.click(await screen.findByRole("treeitem", { name: "app.py" }));
    const editor = await screen.findByLabelText("code editor");
    await waitFor(() => expect(editor).toHaveValue("print('hi')"));

    fireEvent.change(editor, { target: { value: "print('bye')" } });
    // Dirty state enables the Save button and shows the dirty indicator.
    const saveButton = screen.getByRole("button", { name: "Save" });
    expect(saveButton).toBeEnabled();

    fireEvent.keyDown(window, { key: "s", ctrlKey: true });

    await waitFor(() =>
      expect(mockedSaveProjectFile).toHaveBeenCalledWith("p1", "src/app.py", "print('bye')"),
    );
    await waitFor(() =>
      expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projects", "p1", "files"] }),
    );
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["projects", "p1", "git", "status"] });
    // Buffer is clean again after a successful save.
    await waitFor(() => expect(screen.getByRole("button", { name: "Save" })).toBeDisabled());
  });

  it("does not save when nothing is dirty", async () => {
    renderShell();

    fireEvent.click(await screen.findByRole("treeitem", { name: "app.py" }));
    await screen.findByLabelText("code editor");

    fireEvent.keyDown(window, { key: "s", ctrlKey: true });
    expect(mockedSaveProjectFile).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });
});
