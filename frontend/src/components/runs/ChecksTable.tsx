import type { TestCheck } from "../../types/contracts";
import { TestOutcomeBadge } from "../common/StatusBadge";

export function ChecksTable({ checks }: { checks: TestCheck[] }) {
  if (checks.length === 0) {
    return (
      <div className="card help-text">
        No check results recorded yet for this run.
      </div>
    );
  }

  return (
    <div className="card table-wrap">
      <h3 style={{ marginTop: 0 }}>Checks ({checks.length})</h3>
      <table>
        <thead>
          <tr>
            <th>Check</th>
            <th>Outcome</th>
            <th>Duration</th>
            <th>Message</th>
          </tr>
        </thead>
        <tbody>
          {checks.map((check) => (
            <tr key={check.name}>
              <td className="mono">{check.name}</td>
              <td>
                <TestOutcomeBadge outcome={check.outcome} />
              </td>
              <td className="help-text">
                {check.duration_ms !== null ? `${check.duration_ms} ms` : "—"}
              </td>
              <td>{check.message ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
