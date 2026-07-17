import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { FileTree, buildTree } from "./FileTree";

describe("buildTree", () => {
  it("nests flat POSIX paths into folders and files", () => {
    const tree = buildTree(["src/app/page.tsx", "src/lib/utils.ts", "README.md"]);

    expect(tree.map((n) => n.name)).toEqual(["src", "README.md"]); // Folders first.
    const src = tree[0];
    expect(src.children!.map((n) => n.name)).toEqual(["app", "lib"]);
    expect(src.children![0].children!.map((n) => n.path)).toEqual(["src/app/page.tsx"]);
  });

  it("sorts folders before files and both alphabetically", () => {
    const tree = buildTree(["b.txt", "a.txt", "zdir/x.txt", "adir/y.txt"]);
    expect(tree.map((n) => n.name)).toEqual(["adir", "zdir", "a.txt", "b.txt"]);
  });
});

describe("FileTree", () => {
  it("renders files and calls onSelect with the full path", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(
      <FileTree
        paths={["src/app.py", "README.md"]}
        selectedPath={null}
        onSelect={onSelect}
      />,
    );

    await user.click(screen.getByRole("treeitem", { name: "app.py" }));
    expect(onSelect).toHaveBeenCalledWith("src/app.py");
  });

  it("collapses and expands folders on click", async () => {
    const user = userEvent.setup();
    render(<FileTree paths={["src/app.py"]} selectedPath={null} onSelect={vi.fn()} />);

    expect(screen.getByText("app.py")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /src/ }));
    expect(screen.queryByText("app.py")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /src/ }));
    expect(screen.getByText("app.py")).toBeInTheDocument();
  });

  it("marks dirty files with an unsaved-changes dot", () => {
    render(
      <FileTree
        paths={["a.txt", "b.txt"]}
        selectedPath={null}
        onSelect={vi.fn()}
        dirtyPaths={new Set(["a.txt"])}
      />,
    );
    expect(screen.getAllByLabelText("unsaved changes")).toHaveLength(1);
  });

  it("shows an empty state when there are no files", () => {
    render(<FileTree paths={[]} selectedPath={null} onSelect={vi.fn()} />);
    expect(screen.getByText("No files yet.")).toBeInTheDocument();
  });
});
