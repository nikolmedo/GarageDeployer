"use client";

import { useMemo, useState } from "react";
import { ChevronDown, ChevronRight, File as FileIcon, Folder } from "lucide-react";
import { cn } from "@/lib/utils";

interface TreeNode {
  name: string;
  /** Full POSIX path from the workspace root. */
  path: string;
  children: TreeNode[] | null; // null -> file, array -> folder
}

/** Build a nested tree from a flat list of POSIX paths ("src/app/page.tsx"). */
export function buildTree(paths: string[]): TreeNode[] {
  const root: TreeNode = { name: "", path: "", children: [] };
  for (const path of paths) {
    const segments = path.split("/").filter(Boolean);
    let node = root;
    segments.forEach((segment, i) => {
      const isFile = i === segments.length - 1;
      const childPath = node.path ? `${node.path}/${segment}` : segment;
      let child = node.children!.find((c) => c.name === segment);
      if (!child) {
        child = { name: segment, path: childPath, children: isFile ? null : [] };
        node.children!.push(child);
      } else if (!isFile && child.children === null) {
        // A file and a folder share a name (shouldn't happen with sane
        // workspaces) -- promote to folder so descendants still render.
        child.children = [];
      }
      node = child;
    });
  }
  const sort = (nodes: TreeNode[]): TreeNode[] => {
    nodes.sort((a, b) => {
      const aFolder = a.children !== null;
      const bFolder = b.children !== null;
      if (aFolder !== bFolder) return aFolder ? -1 : 1; // Folders first.
      return a.name.localeCompare(b.name);
    });
    for (const node of nodes) if (node.children) sort(node.children);
    return nodes;
  };
  return sort(root.children!);
}

interface FileTreeProps {
  paths: string[];
  selectedPath: string | null;
  onSelect: (path: string) => void;
  /** Files with unsaved edits -- rendered with a dirty dot. */
  dirtyPaths?: ReadonlySet<string>;
  /** Files that just arrived via the generation stream -- subtly highlighted. */
  highlightPaths?: ReadonlySet<string>;
}

export function FileTree({ paths, selectedPath, onSelect, dirtyPaths, highlightPaths }: FileTreeProps) {
  const tree = useMemo(() => buildTree(paths), [paths]);
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());

  const toggle = (path: string) =>
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });

  if (paths.length === 0) {
    return <p className="p-3 text-sm text-muted-foreground">No files yet.</p>;
  }

  return (
    <div className="flex flex-col gap-0.5 p-2 font-mono text-sm" role="tree">
      {tree.map((node) => (
        <TreeRow
          key={node.path}
          node={node}
          depth={0}
          collapsed={collapsed}
          onToggle={toggle}
          selectedPath={selectedPath}
          onSelect={onSelect}
          dirtyPaths={dirtyPaths}
          highlightPaths={highlightPaths}
        />
      ))}
    </div>
  );
}

function TreeRow({
  node,
  depth,
  collapsed,
  onToggle,
  selectedPath,
  onSelect,
  dirtyPaths,
  highlightPaths,
}: {
  node: TreeNode;
  depth: number;
  collapsed: Set<string>;
  onToggle: (path: string) => void;
  selectedPath: string | null;
  onSelect: (path: string) => void;
  dirtyPaths?: ReadonlySet<string>;
  highlightPaths?: ReadonlySet<string>;
}) {
  const isFolder = node.children !== null;
  const isCollapsed = collapsed.has(node.path);
  const indent = { paddingLeft: `${depth * 12 + 4}px` };

  if (isFolder) {
    return (
      <div role="treeitem" aria-expanded={!isCollapsed} aria-selected={false} aria-label={node.name}>
        <button
          type="button"
          className="flex w-full items-center gap-1 rounded px-1 py-0.5 text-left text-muted-foreground hover:bg-muted hover:text-foreground"
          style={indent}
          onClick={() => onToggle(node.path)}
        >
          {isCollapsed ? <ChevronRight className="size-3.5 shrink-0" /> : <ChevronDown className="size-3.5 shrink-0" />}
          <Folder className="size-3.5 shrink-0" />
          <span className="truncate">{node.name}</span>
        </button>
        {!isCollapsed &&
          node.children!.map((child) => (
            <TreeRow
              key={child.path}
              node={child}
              depth={depth + 1}
              collapsed={collapsed}
              onToggle={onToggle}
              selectedPath={selectedPath}
              onSelect={onSelect}
              dirtyPaths={dirtyPaths}
              highlightPaths={highlightPaths}
            />
          ))}
      </div>
    );
  }

  const isSelected = node.path === selectedPath;
  const isDirty = dirtyPaths?.has(node.path) ?? false;
  const isHighlighted = highlightPaths?.has(node.path) ?? false;

  return (
    <button
      type="button"
      role="treeitem"
      aria-selected={isSelected}
      className={cn(
        "flex w-full items-center gap-1 rounded px-1 py-0.5 text-left hover:bg-muted",
        isSelected && "bg-muted text-foreground",
        isHighlighted && "animate-pulse text-primary",
      )}
      style={indent}
      onClick={() => onSelect(node.path)}
    >
      <FileIcon className="size-3.5 shrink-0 text-muted-foreground" />
      <span className="truncate">{node.name}</span>
      {isDirty && <span className="ml-auto size-1.5 shrink-0 rounded-full bg-primary" aria-label="unsaved changes" />}
    </button>
  );
}
