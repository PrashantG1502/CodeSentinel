import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { createRun } from "../api/runs";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { RunSubmissionForm } from "../components/runs/RunSubmissionForm";
import { useRecentRuns } from "../hooks/useRecentRuns";
import type { RunCreateRequest } from "../types/contracts";

export function NewRunPage() {
  const navigate = useNavigate();
  const { addRunId } = useRecentRuns();
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const handleCreateRun = async (payload: RunCreateRequest) => {
    setSubmitting(true);
    setError(null);
    try {
      const created = await createRun(payload);
      addRunId(created.run_id);
      navigate(`/run/${created.run_id}`);
    } catch (err) {
      setError(err);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="stack">
      <div className="row-between">
        <div className="stack" style={{ gap: "0.2rem" }}>
          <h1 style={{ margin: 0, fontSize: "1.4rem" }}>New Verification Run</h1>
          <span className="help-text">
            Pin a repository URL and exact 40-character Git commit SHA.
          </span>
        </div>
        <Link to="/" className="btn btn-sm">
          Back to Dashboard
        </Link>
      </div>

      <ErrorBanner error={error} />
      <RunSubmissionForm submitting={submitting} onSubmit={handleCreateRun} />
    </div>
  );
}
