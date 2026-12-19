import { FileCode2 } from "lucide-react";
import { sanitizeLogText } from "../../utils/safeText.ts";
import "./CodePreviewPanel.css";

export interface CodePreviewPanelProps {
  filePath: string;
  content: string;
  sizeBytes?: number | null;
  truncated?: boolean;
}

export function CodePreviewPanel({
  filePath,
  content,
  sizeBytes,
  truncated,
}: CodePreviewPanelProps) {
  const sanitized = sanitizeLogText(content);
  const lines = sanitized.length > 0 ? sanitized.split("\n") : [];

  return (
    <div className="cs-stack" style={{ gap: "var(--space-2)" }}>
      <div className="cs-row-between">
        <span className="cs-mono" style={{ display: "inline-flex", alignItems: "center", gap: "6px", fontWeight: 600 }}>
          <FileCode2 size={15} aria-hidden="true" />
          <span>{filePath}</span>
        </span>
        <span className="cs-help cs-mono">
          {lines.length} {lines.length === 1 ? "line" : "lines"}
          {typeof sizeBytes === "number" ? ` · ${sizeBytes} B` : ""}
        </span>
      </div>

      {truncated ? (
        <div className="cs-log-notice" role="status">
          Preview truncated at maximum preview size ({sizeBytes ?? 0} bytes total).
        </div>
      ) : null}

      {lines.length === 0 ? (
        <p className="cs-help" style={{ margin: 0 }}>
          File is empty or has no printable text content.
        </p>
      ) : (
        <div
          className="cs-code-preview"
          tabIndex={0}
          role="region"
          aria-label={`Code preview for ${filePath}`}
        >
          <table className="cs-code-table">
            <tbody>
              {lines.map((line, idx) => (
                <tr key={idx}>
                  <td className="cs-code-ln" aria-hidden="true">
                    {idx + 1}
                  </td>
                  <td>
                    <code>{line}</code>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
