import { Link } from "react-router-dom";
import type { RunStatusResponse } from "../../types/contracts";
import { JobStatusBadge, TestOutcomeBadge } from "../common/StatusBadge";

interface RecentRunsTableProps {
  runs: RunStatusResponse[];
  onRemove?: (runId: string) => void;
}

export function RecentRunsTable({ runs, onRemove }: RecentRunsTableProps) {
  return (
    <div className="card table-wrap">
      <table>
        <thead>
          <tr>
            <th>Run</th>
            <th>Commit</th>
            <th>Job Status</th>
            <th>Test Outcome</th>
            <th>Created</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <tr key={run.run_id}>
              <td>
                <div className="mono">
                  <Link to={`/run/${run.run_id}`}>{run.run_id.slice(0, 8)}...</Link>
                </div>
                <div className="help-text">{run.repo_url}</div>
              </td>
              <td className="mono">{run.commit_sha.slice(0, 8)}</td>
              <td>
                <JobStatusBadge status={run.job_status} />
              </td>
              <td>
                <TestOutcomeBadge outcome={run.test_outcome} />
              </td>
              <td className="help-text">
                {new Date(run.created_at).toLocaleString()}
              </td>
              <td>
                <div className="row">
                  <Link to={`/run/${run.run_id}`} className="btn btn-sm">
                    View
                  </Link>
                  {onRemove ? (
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => onRemove(run.run_id)}
                      aria-label={`Remove ${run.run_id} from recent list`}
                    >
                      Hide
                    </button>
                  ) : null}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
