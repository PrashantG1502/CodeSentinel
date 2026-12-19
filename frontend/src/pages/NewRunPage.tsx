import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { Terminal } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import { SUPPORTED_CHECK_NAMES, type RunCreateRequest } from '../api/contracts.ts';
import { formatApiErrorMessage, isApiError } from '../api/errors.ts';
import { createRun } from '../api/runs.ts';
import {
  PIPELINE_STAGE_DEFINITIONS,
  VerificationPipeline,
  type PipelineStage,
} from '../components/runs/VerificationPipeline.tsx';
import { DisconnectedState } from '../components/states/DisconnectedState.tsx';
import { ErrorState } from '../components/states/ErrorState.tsx';
import { JobStatusBadge } from '../components/status/JobStatusBadge.tsx';
import { TestOutcomeBadge } from '../components/status/TestOutcomeBadge.tsx';
import '../components/ui.css';
import { DEMO_RESULTS_MAP } from '../demo/demoData.ts';
import { useRecentRuns } from '../hooks/useRecentRuns.ts';
import { useOptionalDemo } from '../demo/DemoContext.tsx';
import { sanitizeLogText } from '../utils/safeText.ts';

const SHA_40_RE = /^[0-9a-fA-F]{40}$/;
const IDEMPOTENCY_KEY_RE = /^[a-zA-Z0-9._:/-]+$/;

function redactRepoUrlForPreview(rawUrl: string): string {
  const trimmed = rawUrl.trim();
  if (!trimmed) {
    return '(enter repository URL)';
  }
  try {
    const parsed = new URL(trimmed);
    if (parsed.username || parsed.password) {
      return `${parsed.protocol}//[redacted-credentials]@${parsed.host}${parsed.pathname}${parsed.search}${parsed.hash}`;
    }
    return trimmed;
  } catch {
    return trimmed.replace(/(\/\/)[^/@\s]+@/, '$1[redacted-credentials]@');
  }
}

interface FormValues {
  repoUrl: string;
  commitSha: string;
  branch: string;
  timeoutSeconds: string;
  idempotencyKey: string;
}

function validateNewRunForm(values: FormValues): Record<string, string> {
  const errors: Record<string, string> = {};

  const trimmedUrl = values.repoUrl.trim();
  if (!trimmedUrl) {
    errors.repoUrl = 'Repository URL is required.';
  } else if (trimmedUrl.length > 512 || /\s/.test(trimmedUrl)) {
    errors.repoUrl = 'Repository URL must be 1..512 characters with no whitespace.';
  } else {
    try {
      const parsed = new URL(trimmedUrl);
      if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
        errors.repoUrl = 'Repository URL must use http:// or https://.';
      } else if (parsed.username || parsed.password) {
        errors.repoUrl = 'Repository URL must not contain embedded credentials.';
      }
    } catch {
      errors.repoUrl = 'Enter a valid HTTP/HTTPS repository URL.';
    }
  }

  const trimmedSha = values.commitSha.trim();
  if (!SHA_40_RE.test(trimmedSha)) {
    errors.commitSha =
      'Commit SHA must be a full 40-character hexadecimal Git SHA-1.';
  }

  const trimmedBranch = values.branch.trim();
  if (trimmedBranch) {
    if (
      trimmedBranch.length > 256 ||
      /\s/.test(trimmedBranch) ||
      trimmedBranch.startsWith('-') ||
      trimmedBranch.startsWith('/') ||
      trimmedBranch.endsWith('/') ||
      trimmedBranch.includes('..') ||
      trimmedBranch.includes('\\')
    ) {
      errors.branch = 'Branch must be a valid Git ref name without spaces or "..".';
    }
  }

  const parsedTimeout = Number(values.timeoutSeconds);
  if (
    !Number.isInteger(parsedTimeout) ||
    parsedTimeout < 5 ||
    parsedTimeout > 600
  ) {
    errors.timeoutSeconds =
      'Timeout must be a whole number between 5 and 600 seconds.';
  }

  const trimmedKey = values.idempotencyKey.trim();
  if (trimmedKey) {
    if (trimmedKey.length > 128 || !IDEMPOTENCY_KEY_RE.test(trimmedKey)) {
      errors.idempotencyKey =
        'Idempotency key may only contain letters, digits, ".", "_", ":", "/", and "-".';
    }
  }

  return errors;
}

export function NewRunPage() {
  const navigate = useNavigate();
  const demo = useOptionalDemo();
  const { addRunId } = useRecentRuns();
  const inFlightRef = useRef(false);

  const [repoUrl, setRepoUrl] = useState('');
  const [commitSha, setCommitSha] = useState('');
  const [branch, setBranch] = useState('');
  const [timeoutSeconds, setTimeoutSeconds] = useState('60');
  const [selectedChecks, setSelectedChecks] = useState<string[]>([]);
  const [idempotencyKey, setIdempotencyKey] = useState('');

  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<unknown>(null);

  // Demo-mode-only local pipeline preview state (zero backend calls).
  const [simState, setSimState] = useState<'idle' | 'running' | 'completed' | 'cancelled'>('idle');
  const [simStepIndex, setSimStepIndex] = useState<number>(-1);
  const [simLogs, setSimLogs] = useState<string[]>([]);
  const simTimersRef = useRef<number[]>([]);
  const simRunningRef = useRef(false);

  const clearSimTimers = useCallback(() => {
    for (const timer of simTimersRef.current) {
      window.clearTimeout(timer);
    }
    simTimersRef.current = [];
  }, []);

  useEffect(() => clearSimTimers, [clearSimTimers]);

  const startDemoSimulation = useCallback(() => {
    if (simRunningRef.current) {
      return;
    }
    clearSimTimers();
    simRunningRef.current = true;
    setSimState('running');
    setSimStepIndex(0);
    setSimLogs([
      '[demo-preview] Initializing simulated sample pipeline for acme/payment-service @ 7f8a9b2...',
      '[demo-preview] Stage 1/5: Preparing sample workspace (local fixture, no runner mutated)...',
    ]);

    const demoResult = DEMO_RESULTS_MAP['demo-run-001'];
    const baseLogs = (demoResult?.logs_excerpt ?? '').split('\n').filter(Boolean);

    const stepUpdates: Array<{ delayMs: number; step: number; lines: string[] }> = [
      {
        delayMs: 320,
        step: 1,
        lines: ['[demo-preview] Stage 2/5: Static analysis (tsc & ruff sample checks)...'],
      },
      {
        delayMs: 640,
        step: 2,
        lines: [
          '[demo-preview] Stage 3/5: Automated tests (sample npm_test)...',
          ...(baseLogs.length > 0 ? baseLogs.slice(0, 3) : ['[demo] Sample test failure in tests/webhook.test.ts']),
        ],
      },
      {
        delayMs: 960,
        step: 3,
        lines: ['[demo-preview] Stage 4/5: Impact analysis (sample import graph & heuristic risk 52/100)...'],
      },
      {
        delayMs: 1280,
        step: 4,
        lines: ['[demo-preview] Stage 5/5: Patch proposals ready for human review (not applied)...'],
      },
    ];

    for (const entry of stepUpdates) {
      const id = window.setTimeout(() => {
        setSimStepIndex(entry.step);
        setSimLogs((prev) => [...prev, ...entry.lines]);
      }, entry.delayMs);
      simTimersRef.current.push(id);
    }

    const doneId = window.setTimeout(() => {
      simRunningRef.current = false;
      setSimStepIndex(PIPELINE_STAGE_DEFINITIONS.length);
      setSimState('completed');
      setSimLogs((prev) => [
        ...prev,
        '[demo-preview] Simulation complete. Sample summary: 2/3 checks passed, 1 failed (Demo Mode only).',
      ]);
    }, 1600);
    simTimersRef.current.push(doneId);
  }, [clearSimTimers]);

  const cancelDemoSimulation = useCallback(() => {
    clearSimTimers();
    simRunningRef.current = false;
    setSimState('cancelled');
    setSimLogs((prev) => [
      ...prev,
      '[demo-preview] Sample pipeline simulation cancelled by user.',
    ]);
  }, [clearSimTimers]);

  const demoStages: PipelineStage[] = useMemo(
    () =>
      PIPELINE_STAGE_DEFINITIONS.map((def, idx) => {
        if (simState === 'idle') {
          return {
            id: def.id,
            step: def.step,
            title: def.title,
            detail: def.defaultDetail,
            status: 'pending',
          };
        }
        if (simState === 'cancelled') {
          return {
            id: def.id,
            step: def.step,
            title: def.title,
            detail: idx <= simStepIndex ? 'Stopped before completion' : def.defaultDetail,
            status: idx <= simStepIndex ? 'warning' : 'pending',
          };
        }
        if (simState === 'completed') {
          return {
            id: def.id,
            step: def.step,
            title: def.title,
            detail: idx === 2 ? 'Sample failure recorded (tests/webhook.test.ts)' : 'Sample stage complete',
            status: idx === 2 ? 'failed' : 'completed',
          };
        }
        if (idx < simStepIndex) {
          return {
            id: def.id,
            step: def.step,
            title: def.title,
            detail: 'Sample stage complete',
            status: 'completed',
          };
        }
        if (idx === simStepIndex) {
          return {
            id: def.id,
            step: def.step,
            title: def.title,
            detail: 'Simulating sample stage...',
            status: 'active',
          };
        }
        return {
          id: def.id,
          step: def.step,
          title: def.title,
          detail: def.defaultDetail,
          status: 'pending',
        };
      }),
    [simState, simStepIndex],
  );

  const realPreviewStages: PipelineStage[] = useMemo(
    () =>
      PIPELINE_STAGE_DEFINITIONS.map((def, idx) => ({
        id: def.id,
        step: def.step,
        title: def.title,
        detail:
          submitting && idx === 0
            ? 'Dispatching run request to backend...'
            : def.defaultDetail,
        status: submitting && idx === 0 ? 'active' : 'pending',
      })),
    [submitting],
  );

  const toggleCheck = (checkName: string) => {
    setSelectedChecks((prev) =>
      prev.includes(checkName)
        ? prev.filter((item) => item !== checkName)
        : [...prev, checkName],
    );
  };

  if (demo?.isDemoMode) {
    return (
      <section aria-labelledby="new-run-demo-heading" className="cs-stack">
        <div className="cs-card cs-stack">
          <div className="cs-row-between">
            <h2 id="new-run-demo-heading" className="cs-card-title">
              New Verification Run (Demo Mode)
            </h2>
            <span className="badge badge-warning cs-demo-badge">DEMO MODE — SAMPLE DATA</span>
          </div>
          <p className="cs-help" style={{ margin: 0 }}>
            Live verification submission is disabled in Demo Mode so sample exploration never
            dispatches jobs or mutates backend state. Run a local sample pipeline preview below
            or inspect the pre-populated sample run.
          </p>
          <div className="cs-row">
            <button
              type="button"
              className="cs-button cs-button--primary"
              onClick={startDemoSimulation}
              disabled={simState === 'running'}
            >
              {simState === 'running' ? 'Simulating Sample Run...' : 'Simulate Sample Pipeline'}
            </button>
            {simState === 'running' && (
              <button
                type="button"
                className="cs-button cs-button--danger"
                onClick={cancelDemoSimulation}
              >
                Cancel Simulation
              </button>
            )}
            <Link to="/run/demo-run-001" className="cs-button">
              Inspect Sample Run (demo-run-001)
            </Link>
            <Link to="/repositories" className="cs-button">
              Browse Sample Repositories
            </Link>
          </div>
        </div>

        <VerificationPipeline
          stages={demoStages}
          title="Sample Verification Pipeline"
          subtitle="Simulated 5-stage preview using local Demo Mode fixtures (no backend execution)."
          badgeText={
            simState === 'running'
              ? 'Demo preview: running'
              : simState === 'completed'
                ? 'Demo preview: complete'
                : simState === 'cancelled'
                  ? 'Demo preview: cancelled'
                  : 'Demo preview: ready'
          }
        />

        <section className="cs-card cs-stack" aria-label="Sample pipeline terminal output">
          <div className="cs-row-between">
            <h3 className="cs-card-title">
              <Terminal size={16} aria-hidden="true" />
              <span>Sample Pipeline Output</span>
            </h3>
            <span className="cs-card-meta cs-mono">
              {simLogs.length} {simLogs.length === 1 ? 'line' : 'lines'}
            </span>
          </div>
          <pre className="cs-log-pre" tabIndex={0} aria-live="polite">
            <code>
              {sanitizeLogText(
                simLogs.length > 0
                  ? simLogs.join('\n')
                  : '[demo-preview] Click "Simulate Sample Pipeline" to preview the 5-stage workflow locally.',
              )}
            </code>
          </pre>
        </section>

        {simState === 'completed' && (
          <section
            className="cs-card cs-stack"
            aria-label="Simulated sample completion summary"
          >
            <div className="cs-row-between">
              <h3 className="cs-card-title">Sample Completion Summary (Demo Preview)</h3>
              <div className="cs-row">
                <JobStatusBadge status="completed" />
                <TestOutcomeBadge outcome="failed" />
              </div>
            </div>
            <p className="cs-help" style={{ margin: 0 }}>
              Simulated Demo Preview — Not a Real Verification. Sample fixture{' '}
              <span className="cs-mono">demo-run-001</span> completed execution with 1 failed test
              suite (<span className="cs-mono">tests/webhook.test.ts</span>) and 2 findings.
            </p>
            <div className="cs-row">
              <Link to="/run/demo-run-001" className="cs-button cs-button--primary">
                Open Sample Run Details
              </Link>
              <Link to="/patch-review/demo-run-001" className="cs-button">
                Review Sample Patches
              </Link>
            </div>
          </section>
        )}
      </section>
    );
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (inFlightRef.current || submitting) {
      return;
    }

    const validation = validateNewRunForm({
      repoUrl,
      commitSha,
      branch,
      timeoutSeconds,
      idempotencyKey,
    });
    setFieldErrors(validation);
    setSubmitError(null);
    if (Object.keys(validation).length > 0) {
      return;
    }

    const payload: RunCreateRequest = {
      repo_url: repoUrl.trim(),
      commit_sha: commitSha.trim().toLowerCase(),
      checks_requested: selectedChecks,
      timeout_seconds: Number.parseInt(timeoutSeconds, 10),
    };

    if (branch.trim()) {
      payload.branch = branch.trim();
    }
    if (idempotencyKey.trim()) {
      payload.idempotency_key = idempotencyKey.trim();
    }

    inFlightRef.current = true;
    setSubmitting(true);
    try {
      const created = await createRun(payload);
      addRunId(created.run_id);
      navigate(`/run/${created.run_id}`);
    } catch (err) {
      setSubmitError(err);
    } finally {
      inFlightRef.current = false;
      setSubmitting(false);
    }
  };

  const apiErr = isApiError(submitError) ? submitError : null;
  const isDisconnected =
    apiErr?.kind === 'network_unavailable' || apiErr?.statusCode === 503;

  return (
    <section aria-labelledby="new-run-heading" className="cs-stack">
      <div className="cs-row-between">
        <div>
          <h2 id="new-run-heading" className="cs-card-title">
            Submit Verification Run
          </h2>
          <p className="cs-help" style={{ margin: '4px 0 0' }}>
            Pin an accessible repository URL and exact 40-character Git commit SHA.
          </p>
        </div>
        <Link to="/" className="cs-button">
          Back to Dashboard
        </Link>
      </div>

      {submitError ? (
        isDisconnected ? (
          <DisconnectedState
            title="Backend API unavailable"
            description={formatApiErrorMessage(submitError)}
          />
        ) : (
          <ErrorState
            title="Failed to create verification run"
            description={formatApiErrorMessage(submitError)}
            code={apiErr?.code}
            requestId={apiErr?.requestId}
            details={apiErr?.details}
          />
        )
      ) : null}

      <form className="cs-card cs-stack" onSubmit={handleSubmit} noValidate>
        <div className="cs-field">
          <label htmlFor="repo-url" className="cs-label">
            Repository URL *
          </label>
          <input
            id="repo-url"
            className="cs-input"
            type="url"
            placeholder="https://github.com/example-org/codesentinel-sample"
            value={repoUrl}
            onChange={(e) => setRepoUrl(e.target.value)}
            disabled={submitting}
            required
          />
          <span className="cs-help">
            Must be an HTTP or HTTPS URL without embedded credentials.
          </span>
          {fieldErrors.repoUrl && (
            <span className="cs-field-error" role="alert">
              {fieldErrors.repoUrl}
            </span>
          )}
        </div>

        <div className="cs-field">
          <label htmlFor="commit-sha" className="cs-label">
            Pinned Commit SHA (40 hex characters) *
          </label>
          <input
            id="commit-sha"
            className="cs-input cs-mono"
            type="text"
            placeholder="a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
            value={commitSha}
            onChange={(e) => setCommitSha(e.target.value)}
            maxLength={40}
            disabled={submitting}
            required
          />
          {fieldErrors.commitSha && (
            <span className="cs-field-error" role="alert">
              {fieldErrors.commitSha}
            </span>
          )}
        </div>

        <div className="cs-form-grid">
          <div className="cs-field">
            <label htmlFor="branch" className="cs-label">
              Branch (optional)
            </label>
            <input
              id="branch"
              className="cs-input"
              type="text"
              placeholder="main"
              value={branch}
              onChange={(e) => setBranch(e.target.value)}
              disabled={submitting}
            />
            {fieldErrors.branch && (
              <span className="cs-field-error" role="alert">
                {fieldErrors.branch}
              </span>
            )}
          </div>

          <div className="cs-field">
            <label htmlFor="timeout-seconds" className="cs-label">
              Timeout (seconds)
            </label>
            <input
              id="timeout-seconds"
              className="cs-input"
              type="number"
              min={5}
              max={600}
              value={timeoutSeconds}
              onChange={(e) => setTimeoutSeconds(e.target.value)}
              disabled={submitting}
            />
            {fieldErrors.timeoutSeconds && (
              <span className="cs-field-error" role="alert">
                {fieldErrors.timeoutSeconds}
              </span>
            )}
          </div>
        </div>

        <fieldset className="cs-field" style={{ border: 0, margin: 0, padding: 0 }}>
          <legend className="cs-label" style={{ marginBottom: '6px' }}>
            Requested Checks (optional — auto-detected when none selected)
          </legend>
          <div className="cs-row">
            {SUPPORTED_CHECK_NAMES.map((checkName) => {
              const checked = selectedChecks.includes(checkName);
              return (
                <label
                  key={checkName}
                  className={`cs-check-pill${checked ? ' cs-check-pill--active' : ''}`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggleCheck(checkName)}
                    disabled={submitting}
                  />
                  <span className="cs-mono">{checkName}</span>
                </label>
              );
            })}
          </div>
        </fieldset>

        <div className="cs-field">
          <label htmlFor="idempotency-key" className="cs-label">
            Idempotency Key (optional)
          </label>
          <input
            id="idempotency-key"
            className="cs-input cs-mono"
            type="text"
            placeholder="run-create-001"
            value={idempotencyKey}
            onChange={(e) => setIdempotencyKey(e.target.value)}
            disabled={submitting}
          />
          {fieldErrors.idempotencyKey && (
            <span className="cs-field-error" role="alert">
              {fieldErrors.idempotencyKey}
            </span>
          )}
        </div>

        <div className="cs-row-between">
          <span className="cs-help">
            Runs execute asynchronously inside the isolated local runner (Option A).
          </span>
          <button
            type="submit"
            className="cs-button cs-button--primary"
            disabled={submitting}
          >
            {submitting ? 'Submitting Run...' : 'Create Verification Run'}
          </button>
        </div>
      </form>

      <VerificationPipeline
        stages={realPreviewStages}
        title="Execution Pipeline Stages"
        subtitle="Stages executed asynchronously by the isolated local runner after submission."
        badgeText={submitting ? 'Submitting to backend' : 'Awaiting submission'}
      />

      <section className="cs-card cs-stack" aria-label="Runner request preview">
        <div className="cs-row-between">
          <h3 className="cs-card-title">
            <Terminal size={16} aria-hidden="true" />
            <span>Runner Log Console</span>
          </h3>
          <span className="cs-card-meta cs-mono">Pre-submission</span>
        </div>
        <pre className="cs-log-pre" tabIndex={0}>
          <code>
            {sanitizeLogText(
              [
                `# Target: ${redactRepoUrlForPreview(repoUrl)}`,
                `# Commit: ${commitSha.trim() || '(enter 40-char SHA)'}`,
                `# Checks: ${selectedChecks.length > 0 ? selectedChecks.join(', ') : 'auto-detect'} · Timeout: ${timeoutSeconds || '60'}s`,
                submitting
                  ? '[client] Dispatching POST /api/v1/runs...'
                  : '[client] Ready. Live runner logs stream on /run/:runId after job creation.',
              ].join('\n'),
            )}
          </code>
        </pre>
      </section>
    </section>
  );
}
