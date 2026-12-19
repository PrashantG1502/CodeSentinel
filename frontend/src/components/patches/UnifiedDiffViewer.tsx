import { sanitizeLogText } from "../../utils/safeText.ts";
import "./UnifiedDiffViewer.css";

interface DiffRow {
  kind: "add" | "del" | "hunk" | "meta" | "context";
  oldLine: number | null;
  newLine: number | null;
  text: string;
}

function parseUnifiedDiff(rawDiff: string): DiffRow[] {
  const lines = sanitizeLogText(rawDiff).split("\n");
  const rows: DiffRow[] = [];
  let oldLine = 0;
  let newLine = 0;

  for (const line of lines) {
    if (line.startsWith("@@")) {
      const match = /@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(line);
      if (match) {
        oldLine = Number.parseInt(match[1], 10);
        newLine = Number.parseInt(match[2], 10);
      }
      rows.push({ kind: "hunk", oldLine: null, newLine: null, text: line });
    } else if (line.startsWith("--- ") || line.startsWith("+++ ")) {
      rows.push({ kind: "meta", oldLine: null, newLine: null, text: line });
    } else if (line.startsWith("+")) {
      rows.push({ kind: "add", oldLine: null, newLine: newLine || null, text: line });
      if (newLine > 0) newLine += 1;
    } else if (line.startsWith("-")) {
      rows.push({ kind: "del", oldLine: oldLine || null, newLine: null, text: line });
      if (oldLine > 0) oldLine += 1;
    } else {
      rows.push({
        kind: "context",
        oldLine: oldLine > 0 ? oldLine : null,
        newLine: newLine > 0 ? newLine : null,
        text: line,
      });
      if (oldLine > 0) oldLine += 1;
      if (newLine > 0) newLine += 1;
    }
  }

  return rows;
}

export interface UnifiedDiffViewerProps {
  diff: string;
  ariaLabel?: string;
}

export function UnifiedDiffViewer({
  diff,
  ariaLabel = "Unified diff preview",
}: UnifiedDiffViewerProps) {
  const rows = parseUnifiedDiff(diff);

  return (
    <div className="cs-diff-wrap" tabIndex={0} role="region" aria-label={ariaLabel}>
      <table className="cs-diff-table">
        <tbody>
          {rows.map((row, idx) => (
            <tr key={idx} className={`cs-diff-line cs-diff-line--${row.kind}`}>
              <td className="cs-diff-ln" aria-hidden="true">
                {row.oldLine ?? ""}
              </td>
              <td className="cs-diff-ln" aria-hidden="true">
                {row.newLine ?? ""}
              </td>
              <td>
                <code>{row.text}</code>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
