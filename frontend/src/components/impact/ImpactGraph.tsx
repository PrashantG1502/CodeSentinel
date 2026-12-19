import type { ImpactDependencyEdge } from "../../types/contracts.ts";
import "./ImpactGraph.css";

export interface ImpactGraphNode {
  path: string;
  role: "high" | "medium" | "test" | "affected";
  roleLabel: string;
  findingCount: number;
}

export interface ImpactGraphProps {
  nodes: ImpactGraphNode[];
  edges: ImpactDependencyEdge[];
  selectedPath: string | null;
  onSelectPath: (path: string | null) => void;
  isDemoMode: boolean;
}

function shortFileName(filePath: string): string {
  const parts = filePath.split("/");
  return parts[parts.length - 1] || filePath;
}

function nodeColors(role: ImpactGraphNode["role"]): {
  fill: string;
  stroke: string;
  text: string;
} {
  switch (role) {
    case "high":
      return {
        fill: "var(--status-error-bg)",
        stroke: "var(--status-error-border)",
        text: "var(--status-error-fg)",
      };
    case "medium":
      return {
        fill: "var(--status-warning-bg)",
        stroke: "var(--status-warning-border)",
        text: "var(--status-warning-fg)",
      };
    case "test":
      return {
        fill: "var(--status-info-bg)",
        stroke: "var(--status-info-border)",
        text: "var(--status-info-fg)",
      };
    case "affected":
    default:
      return {
        fill: "var(--status-neutral-bg)",
        stroke: "var(--status-neutral-border)",
        text: "var(--status-neutral-fg)",
      };
  }
}

export function ImpactGraph({
  nodes,
  edges,
  selectedPath,
  onSelectPath,
  isDemoMode,
}: ImpactGraphProps) {
  if (nodes.length === 0) {
    return (
      <p className="cs-help" style={{ margin: 0 }}>
        No affected files or dependency nodes available to graph for this run.
      </p>
    );
  }

  const width = 560;
  const nodeWidth = 154;
  const nodeHeight = 52;
  const cols = Math.min(3, Math.max(1, nodes.length));
  const rows = Math.ceil(nodes.length / cols);
  const height = Math.max(140, rows * 96 + 32);

  const positions = new Map<string, { x: number; y: number }>();
  nodes.forEach((node, idx) => {
    const col = idx % cols;
    const row = Math.floor(idx / cols);
    const xSpacing = width / (cols + 1);
    const x = xSpacing * (col + 1) - nodeWidth / 2;
    const y = 24 + row * 92;
    positions.set(node.path, { x, y });
  });

  const connectedToSelected = new Set<string>();
  if (selectedPath) {
    connectedToSelected.add(selectedPath);
    for (const edge of edges) {
      if (edge.source === selectedPath) connectedToSelected.add(edge.target);
      if (edge.target === selectedPath) connectedToSelected.add(edge.source);
    }
  }

  return (
    <div className="cs-stack" style={{ gap: "var(--space-2)" }}>
      <div className="cs-impact-graph-wrap">
        <svg
          className="cs-impact-svg"
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          aria-label={`Impact dependency graph with ${nodes.length} files and ${edges.length} edges${
            isDemoMode ? " (Demo Mode sample)" : ""
          }`}
        >
          <defs>
            <marker
              id="cs-arrow"
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--accent-primary)" />
            </marker>
          </defs>

          {edges.map((edge, idx) => {
            const from = positions.get(edge.source);
            const to = positions.get(edge.target);
            if (!from || !to) return null;

            const x1 = from.x + nodeWidth / 2;
            const y1 = from.y + nodeHeight / 2;
            const x2 = to.x + nodeWidth / 2;
            const y2 = to.y + nodeHeight / 2;
            const isHighlighted =
              !selectedPath ||
              edge.source === selectedPath ||
              edge.target === selectedPath;

            return (
              <line
                key={`edge-${idx}-${edge.source}-${edge.target}`}
                x1={x1}
                y1={y1}
                x2={x2}
                y2={y2}
                stroke={isHighlighted ? "var(--accent-primary)" : "var(--border-strong)"}
                strokeWidth={isHighlighted ? 2 : 1.25}
                strokeDasharray={
                  edge.relationship_type === "inferred_test_naming" ? "4 3" : undefined
                }
                opacity={isHighlighted ? 0.9 : 0.35}
                markerEnd="url(#cs-arrow)"
                className="cs-graph-edge"
              >
                <title>{`${edge.source} → ${edge.target}: ${edge.evidence}`}</title>
              </line>
            );
          })}

          {nodes.map((node) => {
            const pos = positions.get(node.path);
            if (!pos) return null;
            const colors = nodeColors(node.role);
            const isSelected = selectedPath === node.path;
            const isDimmed = Boolean(selectedPath && !connectedToSelected.has(node.path));

            return (
              <g
                key={node.path}
                transform={`translate(${pos.x}, ${pos.y})`}
                role="button"
                tabIndex={0}
                aria-pressed={isSelected}
                aria-label={`${shortFileName(node.path)} (${node.roleLabel}, ${node.findingCount} findings)`}
                className="cs-graph-node"
                opacity={isDimmed ? 0.45 : 1}
                onClick={() => onSelectPath(isSelected ? null : node.path)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    onSelectPath(isSelected ? null : node.path);
                  }
                }}
              >
                <rect
                  width={nodeWidth}
                  height={nodeHeight}
                  rx="8"
                  fill={colors.fill}
                  stroke={isSelected ? "var(--accent-primary)" : colors.stroke}
                  strokeWidth={isSelected ? 2.5 : 1.5}
                />
                <text
                  x={nodeWidth / 2}
                  y="21"
                  textAnchor="middle"
                  fill={colors.text}
                  fontSize="12"
                  fontWeight="600"
                  fontFamily="var(--font-mono)"
                >
                  {shortFileName(node.path)}
                </text>
                <text
                  x={nodeWidth / 2}
                  y="38"
                  textAnchor="middle"
                  fill={colors.text}
                  fontSize="10"
                >
                  {node.roleLabel}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {edges.length === 0 && (
        <p className="cs-help" style={{ margin: 0 }}>
          No verified dependency edges available for this run; showing affected file nodes only.
        </p>
      )}
    </div>
  );
}
