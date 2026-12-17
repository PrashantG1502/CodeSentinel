import { useState, type FormEvent } from "react";
import { SUPPORTED_CHECK_NAMES, type RunCreateRequest } from "../../types/contracts";

interface RunSubmissionFormProps {
  submitting: boolean;
  onSubmit: (payload: RunCreateRequest) => Promise<void>;
}

const SHA_40_RE = /^[0-9a-fA-F]{40}$/;

function validateFormInput(values: {
  repoUrl: string;
  commitSha: string;
  timeoutSeconds: number;
}): Record<string, string> {
  const errors: Record<string, string> = {};

  const trimmedUrl = values.repoUrl.trim();
  if (!trimmedUrl) {
    errors.repoUrl = "Repository URL is required.";
  } else {
    try {
      const parsed = new URL(trimmedUrl);
      if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
        errors.repoUrl = "Repository URL must use http:// or https://.";
      } else if (parsed.username || parsed.password) {
        errors.repoUrl = "Repository URL must not contain embedded credentials.";
      }
    } catch {
      errors.repoUrl = "Enter a valid HTTP/HTTPS repository URL.";
    }
  }

  const trimmedSha = values.commitSha.trim();
  if (!SHA_40_RE.test(trimmedSha)) {
    errors.commitSha =
      "Commit SHA must be a full 40-character hexadecimal Git SHA-1.";
  }

  if (
    !Number.isInteger(values.timeoutSeconds) ||
    values.timeoutSeconds < 5 ||
    values.timeoutSeconds > 600
  ) {
    errors.timeoutSeconds = "Timeout must be an integer between 5 and 600 seconds.";
  }

  return errors;
}

export function RunSubmissionForm({ submitting, onSubmit }: RunSubmissionFormProps) {
  const [repoUrl, setRepoUrl] = useState("");
  const [commitSha, setCommitSha] = useState("");
  const [branch, setBranch] = useState("");
  const [selectedChecks, setSelectedChecks] = useState<string[]>([]);
  const [timeoutSeconds, setTimeoutSeconds] = useState(60);
  const [idempotencyKey, setIdempotencyKey] = useState("");
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const toggleCheck = (name: string) => {
    setSelectedChecks((prev) =>
      prev.includes(name) ? prev.filter((item) => item !== name) : [...prev, name]
    );
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const errors = validateFormInput({ repoUrl, commitSha, timeoutSeconds });
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) return;

    const payload: RunCreateRequest = {
      repo_url: repoUrl.trim(),
      commit_sha: commitSha.trim().toLowerCase(),
      timeout_seconds: timeoutSeconds,
      checks_requested: selectedChecks,
    };

    if (branch.trim()) payload.branch = branch.trim();
    if (idempotencyKey.trim()) payload.idempotency_key = idempotencyKey.trim();

    await onSubmit(payload);
  };

  return (
    <form className="card stack" onSubmit={handleSubmit} noValidate>
      <div className="field">
        <label htmlFor="repo-url">Repository URL *</label>
        <input
          id="repo-url"
          className="input"
          type="url"
          placeholder="https://github.com/org/repo"
          value={repoUrl}
          onChange={(e) => setRepoUrl(e.target.value)}
          disabled={submitting}
          required
        />
        <span className="help-text">
          Public/accessible HTTP or HTTPS URL without embedded tokens or passwords.
        </span>
        {fieldErrors.repoUrl ? (
          <span className="field-error" role="alert">
            {fieldErrors.repoUrl}
          </span>
        ) : null}
      </div>

      <div className="field">
        <label htmlFor="commit-sha">Pinned Commit SHA (40 hex chars) *</label>
        <input
          id="commit-sha"
          className="input mono"
          type="text"
          placeholder="a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
          value={commitSha}
          onChange={(e) => setCommitSha(e.target.value)}
          disabled={submitting}
          maxLength={40}
          required
        />
        {fieldErrors.commitSha ? (
          <span className="field-error" role="alert">
            {fieldErrors.commitSha}
          </span>
        ) : null}
      </div>

      <div className="grid-cards">
        <div className="field">
          <label htmlFor="branch">Branch (optional)</label>
          <input
            id="branch"
            className="input"
            type="text"
            placeholder="main"
            value={branch}
            onChange={(e) => setBranch(e.target.value)}
            disabled={submitting}
          />
        </div>

        <div className="field">
          <label htmlFor="timeout-seconds">Timeout (seconds)</label>
          <input
            id="timeout-seconds"
            className="input"
            type="number"
            min={5}
            max={600}
            value={timeoutSeconds}
            onChange={(e) => setTimeoutSeconds(Number(e.target.value))}
            disabled={submitting}
          />
          {fieldErrors.timeoutSeconds ? (
            <span className="field-error" role="alert">
              {fieldErrors.timeoutSeconds}
            </span>
          ) : null}
        </div>
      </div>

      <div className="field">
        <label>Requested Checks (optional — auto-detected when none selected)</label>
        <div className="row">
          {SUPPORTED_CHECK_NAMES.map((checkName) => {
            const active = selectedChecks.includes(checkName);
            return (
              <label
                key={checkName}
                className="row"
                style={{
                  gap: "0.35rem",
                  cursor: "pointer",
                  padding: "0.25rem 0.55rem",
                  borderRadius: "6px",
                  border: "1px solid var(--border-subtle)",
                  backgroundColor: active ? "var(--bg-tertiary)" : "transparent",
                }}
              >
                <input
                  type="checkbox"
                  checked={active}
                  onChange={() => toggleCheck(checkName)}
                  disabled={submitting}
                />
                <span className="mono">{checkName}</span>
              </label>
            );
          })}
        </div>
      </div>

      <div className="field">
        <label htmlFor="idempotency-key">Idempotency Key (optional)</label>
        <input
          id="idempotency-key"
          className="input mono"
          type="text"
          placeholder="run-create-001"
          value={idempotencyKey}
          onChange={(e) => setIdempotencyKey(e.target.value)}
          disabled={submitting}
        />
      </div>

      <div className="row-between">
        <span className="help-text">
          Execution runs asynchronously inside the isolated local runner (Option A).
        </span>
        <button type="submit" className="btn btn-primary" disabled={submitting}>
          {submitting ? "Creating Run..." : "Create Verification Run"}
        </button>
      </div>
    </form>
  );
}
