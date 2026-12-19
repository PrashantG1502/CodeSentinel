import { act, fireEvent, render, screen } from '@testing-library/react';
import { Link, MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { RunDetailPage } from './RunDetailPage.tsx';

const RUN_ID = '550e8400-e29b-41d4-a716-446655440000';
const RUN_ID_2 = '550e8400-e29b-41d4-a716-446655440002';
const SHA = 'a1b2c3d4e5f60718293a4b5c6d7e8f9012345678';

function statusPayload(overrides: Record<string, unknown> = {}) {
  return {
    run_id: RUN_ID,
    repo_url: 'https://github.com/example-org/codesentinel-sample',
    commit_sha: SHA,
    branch: 'main',
    job_status: 'completed',
    test_outcome: 'failed',
    runner_id: 'local-runner-01',
    error_code: null,
    error_message: null,
    created_at: '2026-12-16T09:00:00Z',
    claimed_at: '2026-12-16T09:00:01Z',
    started_at: '2026-12-16T09:00:02Z',
    last_heartbeat_at: '2026-12-16T09:00:03Z',
    completed_at: '2026-12-16T09:00:04Z',
    updated_at: '2026-12-16T09:00:04Z',
    ...overrides,
  };
}

function resultsPayload(overrides: Record<string, unknown> = {}) {
  return {
    run_id: RUN_ID,
    commit_sha: SHA,
    job_status: 'completed',
    test_outcome: 'failed',
    summary: '1 of 2 checks failed.',
    checks: [
      { name: 'ruff', outcome: 'passed', duration_ms: 210, message: 'ok' },
      { name: 'pytest', outcome: 'failed', duration_ms: 940, message: '1 failed' },
    ],
    findings: [],
    logs_excerpt: 'FAILED tests/test_demo.py <script>alert(1)</script>',
    logs_truncated: false,
    metrics: {
      duration_ms: 1150,
      checks_total: 2,
      checks_passed: 1,
      checks_failed: 1,
      checks_error: 0,
      findings_count: 0,
    },
    started_at: '2026-12-16T09:00:02Z',
    completed_at: '2026-12-16T09:00:04Z',
    ...overrides,
  };
}

describe('RunDetailPage (/run/:runId)', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('loads run on direct navigation and preserves it after simulated browser refresh', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`) || url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
        return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not ready' } }), { status: 404 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        return new Response(JSON.stringify(statusPayload()), { status: 200 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        return new Response(JSON.stringify(resultsPayload()), { status: 200 });
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    const firstRender = render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <Routes>
          <Route path="/run/:runId" element={<RunDetailPage />} />
          <Route path="/" element={<div>Dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText('Job: Completed')).toBeInTheDocument();
    expect(screen.getByText('Tests: Failed')).toBeInTheDocument();
    expect(screen.getByText(`Commit: ${SHA}`)).toBeInTheDocument();
    expect(
      screen.getByText(/FAILED tests\/test_demo\.py <script>alert\(1\)<\/script>/),
    ).toBeInTheDocument();

    firstRender.unmount();

    // Simulate browser refresh on the exact same /run/:runId route
    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <Routes>
          <Route path="/run/:runId" element={<RunDetailPage />} />
          <Route path="/" element={<div>Dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText('Job: Completed')).toBeInTheDocument();
    expect(screen.getByText('Tests: Failed')).toBeInTheDocument();
    expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(4);
  });

  it('rejects malformed run IDs and displays backend 404 errors honestly', async () => {
    const { unmount } = render(
      <MemoryRouter initialEntries={['/run/not-a-uuid']}>
        <Routes>
          <Route path="/run/:runId" element={<RunDetailPage />} />
          <Route path="/" element={<div>Dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    );

    expect(screen.getByText(/Invalid verification run ID/i)).toBeInTheDocument();
    unmount();

    vi.spyOn(globalThis, 'fetch').mockImplementation(
      async () =>
        new Response(
          JSON.stringify({
            error: {
              code: 'NOT_FOUND',
              message: `Verification run ${RUN_ID} was not found.`,
              details: [],
              request_id: 'req_404',
            },
          }),
          { status: 404 },
        ),
    );

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <Routes>
          <Route path="/run/:runId" element={<RunDetailPage />} />
          <Route path="/" element={<div>Dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByRole('alert')).toHaveTextContent('NOT_FOUND');
    expect(screen.getByText(/Request ID: req_404/)).toBeInTheDocument();
  });

  it('polls until terminal state without fetching results early and stops when completed even with failed tests', async () => {
    vi.useFakeTimers();

    let statusCallCount = 0;
    let resultsCallCount = 0;
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        resultsCallCount += 1;
        return new Response(
          JSON.stringify(
            resultsPayload({
              findings: [
                {
                  finding_id: '550e8400-e29b-41d4-a716-446655440099',
                  rule_id: 'pytest/assertion',
                  severity: 'high',
                  title: 'Assertion mismatch in test_demo',
                  message: 'Expected 200 but received 500.',
                  file_path: 'tests/test_demo.py',
                  line: 14,
                  column: 5,
                  snippet: 'assert resp.status_code == 200',
                  suggestion: 'Check server validation handler.',
                  category: 'test-failure',
                },
              ],
            }),
          ),
          { status: 200 },
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`) || url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
        return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not ready' } }), { status: 404 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        statusCallCount += 1;
        if (statusCallCount === 1) {
          return new Response(
            JSON.stringify(
              statusPayload({ job_status: 'running', test_outcome: 'not_run' }),
            ),
            { status: 200 },
          );
        }
        return new Response(JSON.stringify(statusPayload()), { status: 200 });
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <Routes>
          <Route path="/run/:runId" element={<RunDetailPage />} />
          <Route path="/" element={<div>Dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    );

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(screen.getByText('Job: Running')).toBeInTheDocument();
    expect(screen.getByText('Polling live status...')).toBeInTheDocument();
    expect(screen.getByText('Execution results pending')).toBeInTheDocument();
    expect(screen.getByText('AI analysis pending')).toBeInTheDocument();
    expect(resultsCallCount).toBe(0);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(2500);
    });
    expect(screen.getByText('Job: Completed')).toBeInTheDocument();
    expect(screen.getByText('Tests: Failed')).toBeInTheDocument();
    expect(screen.queryByText('Polling live status...')).not.toBeInTheDocument();
    expect(resultsCallCount).toBe(1);
    expect(screen.getByText('Assertion mismatch in test_demo')).toBeInTheDocument();
    expect(screen.getByTestId('ai-analysis-panel')).toHaveTextContent(
      'ai: awaiting completion',
    );

    const callsAtTerminal = statusCallCount;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });
    expect(statusCallCount).toBe(callsAtTerminal);
    expect(resultsCallCount).toBe(1);
  });

  it('cancels an active run without unnecessary results requests and shows unverified state', async () => {
    let cancelled = false;
    let resultsCallCount = 0;
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/cancel`) && init?.method === 'POST') {
        cancelled = true;
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            commit_sha: SHA,
            job_status: 'cancelled',
            test_outcome: 'unverified',
            cancelled_at: '2026-12-16T09:01:00Z',
          }),
          { status: 200 },
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`) || url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
        return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not ready' } }), { status: 404 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        return new Response(
          JSON.stringify(
            cancelled
              ? statusPayload({
                  job_status: 'cancelled',
                  test_outcome: 'unverified',
                })
              : statusPayload({
                  job_status: 'queued',
                  test_outcome: 'not_run',
                }),
          ),
          { status: 200 },
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        resultsCallCount += 1;
        return new Response(
          JSON.stringify(
            resultsPayload({
              job_status: cancelled ? 'cancelled' : 'queued',
              test_outcome: cancelled ? 'unverified' : 'not_run',
              checks: [],
              logs_excerpt: null,
              metrics: null,
            }),
          ),
          { status: 200 },
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <Routes>
          <Route path="/run/:runId" element={<RunDetailPage />} />
          <Route path="/" element={<div>Dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    );

    const cancelButton = await screen.findByRole('button', { name: 'Cancel Run' });
    fireEvent.click(cancelButton);

    expect(await screen.findByText('Job: Cancelled')).toBeInTheDocument();
    expect(screen.getByText('Tests: Unverified')).toBeInTheDocument();
    expect(
      screen.getByText('Verification outcome is unverified'),
    ).toBeInTheDocument();
    expect(resultsCallCount).toBe(0);
  });

  it('updates fresh status on partial /results failure, stops polling, and recovers on retry', async () => {
    vi.useFakeTimers();

    let statusCallCount = 0;
    let resultsCallCount = 0;
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`) || url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
        return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not ready' } }), { status: 404 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        statusCallCount += 1;
        if (statusCallCount === 1) {
          return new Response(
            JSON.stringify(
              statusPayload({ job_status: 'running', test_outcome: 'not_run' }),
            ),
            { status: 200 },
          );
        }
        return new Response(
          JSON.stringify(
            statusPayload({ job_status: 'completed', test_outcome: 'failed' }),
          ),
          { status: 200 },
        );
      }

      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        resultsCallCount += 1;
        if (resultsCallCount === 1) {
          return new Response(
            JSON.stringify({
              error: {
                code: 'RESULTS_STORE_ERROR',
                message: 'Results payload temporarily unavailable.',
                details: [],
                request_id: 'req_res_500',
              },
            }),
            { status: 500 },
          );
        }
        return new Response(JSON.stringify(resultsPayload()), { status: 200 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`) || url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
        return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not ready' } }), { status: 404 });
      }

      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <Routes>
          <Route path="/run/:runId" element={<RunDetailPage />} />
          <Route path="/" element={<div>Dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    );

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(screen.getByText('Job: Running')).toBeInTheDocument();
    expect(screen.getByText('Tests: Not run')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Cancel Run' })).toBeInTheDocument();

    // Poll 2: status becomes completed+failed, /results fails with 500
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2500);
    });

    expect(screen.getByText('Job: Completed')).toBeInTheDocument();
    expect(screen.getByText('Tests: Failed')).toBeInTheDocument();
    expect(screen.queryByText('Job: Running')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Cancel Run' })).not.toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent(
      'Unable to load execution results (RESULTS_STORE_ERROR)',
    );
    expect(screen.getByText(/Request ID: req_res_500/)).toBeInTheDocument();
    expect(screen.queryByText('Execution Metrics')).not.toBeInTheDocument();

    // Terminal job stops polling even when /results failed
    const statusAtFailure = statusCallCount;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });
    expect(statusCallCount).toBe(statusAtFailure);
    expect(resultsCallCount).toBe(1);

    // Retry recovers results cleanly
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.getByText('Execution Metrics')).toBeInTheDocument();
    expect(screen.getByText('Checks (2)')).toBeInTheDocument();
    expect(screen.getByText('1 of 2 checks failed.')).toBeInTheDocument();
  });

  it('clears stale status and results immediately when navigating between run IDs', async () => {
    let resolveRun2Status!: (resp: Response) => void;
    const run2StatusPromise = new Promise<Response>((resolve) => {
      resolveRun2Status = resolve;
    });

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`) || url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
        return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not ready' } }), { status: 404 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        return new Response(
          JSON.stringify(
            statusPayload({
              run_id: RUN_ID,
              repo_url: 'https://github.com/example-org/run-one',
              job_status: 'completed',
              test_outcome: 'failed',
            }),
          ),
          { status: 200 },
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        return new Response(
          JSON.stringify(
            resultsPayload({
              run_id: RUN_ID,
              summary: 'Run one summary',
              logs_excerpt: 'RUN_ONE_LOG_OUTPUT',
            }),
          ),
          { status: 200 },
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID_2}`)) {
        return run2StatusPromise;
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID_2}/results`)) {
        return new Response(
          JSON.stringify(
            resultsPayload({
              run_id: RUN_ID_2,
              job_status: 'completed',
              test_outcome: 'passed',
              summary: 'Run two passed cleanly.',
              checks: [
                { name: 'pytest', outcome: 'passed', duration_ms: 420, message: 'ok' },
              ],
              metrics: {
                duration_ms: 420,
                checks_total: 1,
                checks_passed: 1,
                checks_failed: 0,
                checks_error: 0,
                findings_count: 0,
              },
              logs_excerpt: 'RUN_TWO_LOG_OUTPUT',
            }),
          ),
          { status: 200 },
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <Link to={`/run/${RUN_ID_2}`}>Open Run 2</Link>
        <Routes>
          <Route path="/run/:runId" element={<RunDetailPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(
      await screen.findByText('https://github.com/example-org/run-one'),
    ).toBeInTheDocument();
    expect(screen.getByText('Run one summary')).toBeInTheDocument();
    expect(screen.getByText('RUN_ONE_LOG_OUTPUT')).toBeInTheDocument();

    // Navigate to Run 2 while its status request is pending
    fireEvent.click(screen.getByRole('link', { name: 'Open Run 2' }));

    expect(screen.getByText('Loading verification run')).toBeInTheDocument();
    expect(
      screen.queryByText('https://github.com/example-org/run-one'),
    ).not.toBeInTheDocument();
    expect(screen.queryByText('Run one summary')).not.toBeInTheDocument();
    expect(screen.queryByText('RUN_ONE_LOG_OUTPUT')).not.toBeInTheDocument();
    expect(screen.queryByText('Job: Completed')).not.toBeInTheDocument();

    resolveRun2Status(
      new Response(
        JSON.stringify(
          statusPayload({
            run_id: RUN_ID_2,
            repo_url: 'https://github.com/example-org/run-two',
            job_status: 'completed',
            test_outcome: 'passed',
          }),
        ),
        { status: 200 },
      ),
    );

    expect(
      await screen.findByText('https://github.com/example-org/run-two'),
    ).toBeInTheDocument();
    expect(screen.getByText('Job: Completed')).toBeInTheDocument();
    expect(screen.getByText('Tests: Passed')).toBeInTheDocument();
    expect(screen.getByText('Run two passed cleanly.')).toBeInTheDocument();
    expect(screen.getByText('RUN_TWO_LOG_OUTPUT')).toBeInTheDocument();
    expect(screen.queryByText('Run one summary')).not.toBeInTheDocument();
  });

  it('navigates between valid UUID and malformed runId without React hook-order errors', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`) || url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
        return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not ready' } }), { status: 404 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        return new Response(JSON.stringify(statusPayload()), { status: 200 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        return new Response(JSON.stringify(resultsPayload()), { status: 200 });
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <nav>
          <Link to="/run/not-a-uuid">Bad Run</Link>
          <Link to={`/run/${RUN_ID}`}>Good Run</Link>
        </nav>
        <Routes>
          <Route path="/run/:runId" element={<RunDetailPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText('Job: Completed')).toBeInTheDocument();

    // Valid UUID -> malformed runId
    fireEvent.click(screen.getByRole('link', { name: 'Bad Run' }));
    expect(screen.getByText(/Invalid verification run ID/i)).toBeInTheDocument();
    expect(screen.queryByText('Job: Completed')).not.toBeInTheDocument();

    // Malformed runId -> valid UUID
    fireEvent.click(screen.getByRole('link', { name: 'Good Run' }));
    expect(await screen.findByText('Job: Completed')).toBeInTheDocument();
    expect(screen.getByText('1 of 2 checks failed.')).toBeInTheDocument();
  });

  it('hides stale checks, logs, metrics, and findings when status refresh fails (500) and clears all on 404', async () => {
    let mode: 'ok' | 'err500' | 'err404' = 'ok';
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`) || url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
        return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not ready' } }), { status: 404 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        if (mode === 'err500') {
          return new Response(
            JSON.stringify({
              error: {
                code: 'STATUS_STORE_ERROR',
                message: 'Temporary database error.',
                details: [],
                request_id: 'req_stat_500',
              },
            }),
            { status: 500 },
          );
        }
        if (mode === 'err404') {
          return new Response(
            JSON.stringify({
              error: {
                code: 'NOT_FOUND',
                message: 'Run no longer exists.',
                details: [],
                request_id: 'req_stat_404',
              },
            }),
            { status: 404 },
          );
        }
        return new Response(JSON.stringify(statusPayload()), { status: 200 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        return new Response(
          JSON.stringify(
            resultsPayload({
              findings: [
                {
                  finding_id: '550e8400-e29b-41d4-a716-446655440099',
                  rule_id: 'pytest/assertion',
                  severity: 'high',
                  title: 'Stale finding title',
                  message: 'Failure message',
                  file_path: 'tests/test_demo.py',
                  line: 10,
                },
              ],
            }),
          ),
          { status: 200 },
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <Routes>
          <Route path="/run/:runId" element={<RunDetailPage />} />
          <Route path="/" element={<div>Dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText('1 of 2 checks failed.')).toBeInTheDocument();
    expect(screen.getByText('Stale finding title')).toBeInTheDocument();

    // Refresh fails with HTTP 500: suppress stale results & label last-known status
    mode = 'err500';
    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Unable to load verification run (STATUS_STORE_ERROR)',
    );
    expect(
      screen.getByText(/Last-known status \(refresh failed\)/i),
    ).toBeInTheDocument();
    expect(screen.getByText('Job: Completed')).toBeInTheDocument();
    expect(screen.queryByText('1 of 2 checks failed.')).not.toBeInTheDocument();
    expect(screen.queryByText('Execution Metrics')).not.toBeInTheDocument();
    expect(screen.queryByText('Checks (2)')).not.toBeInTheDocument();
    expect(screen.queryByText('Stale finding title')).not.toBeInTheDocument();
    expect(screen.queryByText(/FAILED tests\/test_demo\.py/)).not.toBeInTheDocument();
    expect(
      screen.queryByText('Unable to load execution results'),
    ).not.toBeInTheDocument();

    // Retry fails with HTTP 404: clear even last-known status
    mode = 'err404';
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('NOT_FOUND');
    expect(screen.queryByText('Job: Completed')).not.toBeInTheDocument();
    expect(
      screen.queryByText(/Last-known status \(refresh failed\)/i),
    ).not.toBeInTheDocument();
    expect(screen.queryByText('Stale finding title')).not.toBeInTheDocument();
  });

  it('disables Retry with pending feedback during results retry and preserves status if retry fails', async () => {
    let resolveSecondResults!: (resp: Response) => void;
    let resultsCall = 0;

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`) || url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
        return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not ready' } }), { status: 404 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        return new Response(JSON.stringify(statusPayload()), { status: 200 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        resultsCall += 1;
        if (resultsCall === 1) {
          return new Response(
            JSON.stringify({
              error: {
                code: 'RESULTS_DOWN',
                message: 'Initial results failure.',
                details: [],
                request_id: 'req_r1',
              },
            }),
            { status: 500 },
          );
        }
        return new Promise<Response>((resolve) => {
          resolveSecondResults = resolve;
        });
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <Routes>
          <Route path="/run/:runId" element={<RunDetailPage />} />
          <Route path="/" element={<div>Dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    );

    const retryBtn = await screen.findByRole('button', { name: 'Retry' });
    fireEvent.click(retryBtn);

    // Pending/disabled feedback while retry is in flight
    const pendingRetryBtn = await screen.findByRole('button', { name: 'Retrying...' });
    expect(pendingRetryBtn).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'Retry' })).not.toBeInTheDocument();

    // Retry fails again with 500
    resolveSecondResults(
      new Response(
        JSON.stringify({
          error: {
            code: 'RESULTS_STILL_DOWN',
            message: 'Retry also failed.',
            details: [],
            request_id: 'req_r2',
          },
        }),
        { status: 500 },
      ),
    );

    expect(await screen.findByText(/Request ID: req_r2/)).toBeInTheDocument();
    expect(screen.getByText('Job: Completed')).toBeInTheDocument();
    expect(screen.getByText('Tests: Failed')).toBeInTheDocument();
    expect(screen.queryByText('Execution Metrics')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Retry' })).toBeEnabled();
  });

  it('preserves existing data while same-run manual Refresh is pending', async () => {
    let statusCalls = 0;
    let resolveRefreshStatus!: (resp: Response) => void;

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`) || url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
        return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not ready' } }), { status: 404 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        statusCalls += 1;
        if (statusCalls === 1) {
          return new Response(JSON.stringify(statusPayload()), { status: 200 });
        }
        return new Promise<Response>((resolve) => {
          resolveRefreshStatus = resolve;
        });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        return new Response(JSON.stringify(resultsPayload()), { status: 200 });
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <Routes>
          <Route path="/run/:runId" element={<RunDetailPage />} />
          <Route path="/" element={<div>Dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText('1 of 2 checks failed.')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));
    const refreshingBtn = await screen.findByRole('button', { name: 'Refreshing...' });
    expect(refreshingBtn).toBeDisabled();
    expect(screen.getByText('Job: Completed')).toBeInTheDocument();
    expect(screen.getByText('1 of 2 checks failed.')).toBeInTheDocument();

    resolveRefreshStatus(new Response(JSON.stringify(statusPayload()), { status: 200 }));
    expect(await screen.findByRole('button', { name: 'Refresh' })).toBeEnabled();
  });

  it('renders DisconnectedState when /results returns HTTP 503 or network error', async () => {
    let failureMode: '503' | 'network' = '503';

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`) || url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
        return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not ready' } }), { status: 404 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        return new Response(JSON.stringify(statusPayload()), { status: 200 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        if (failureMode === '503') {
          return new Response(
            JSON.stringify({
              error: {
                code: 'SERVICE_UNAVAILABLE',
                message: 'Results store unavailable.',
                details: [],
                request_id: 'req_503',
              },
            }),
            { status: 503 },
          );
        }
        throw new TypeError('Failed to fetch');
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <Routes>
          <Route path="/run/:runId" element={<RunDetailPage />} />
          <Route path="/" element={<div>Dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    );

    expect(
      await screen.findByText('Execution results unavailable'),
    ).toBeInTheDocument();
    expect(screen.getByText(/Backend returned HTTP 503/)).toBeInTheDocument();
    expect(screen.getByText('Job: Completed')).toBeInTheDocument();

    // Switch to network error and recheck
    failureMode = 'network';
    fireEvent.click(screen.getByRole('button', { name: 'Recheck connection' }));

    expect(
      await screen.findByText(/Backend API is unavailable/i),
    ).toBeInTheDocument();
    expect(screen.getByText('Execution results unavailable')).toBeInTheDocument();
  });

  it('ignores late response or rejection from in-flight RUN_1 after switching to RUN_2', async () => {
    let rejectRun1Late!: (reason: unknown) => void;
    let run1Aborted = false;

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`) || url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
        return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not ready' } }), { status: 404 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        init?.signal?.addEventListener('abort', () => {
          run1Aborted = true;
        });
        // Simulate an uncooperative in-flight fetch that rejects late instead of on abort
        return new Promise<Response>((_resolve, reject) => {
          rejectRun1Late = reject;
        });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID_2}`)) {
        return new Response(
          JSON.stringify(
            statusPayload({
              run_id: RUN_ID_2,
              repo_url: 'https://github.com/example-org/run-two-fresh',
              job_status: 'completed',
              test_outcome: 'passed',
            }),
          ),
          { status: 200 },
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID_2}/results`)) {
        return new Response(
          JSON.stringify(
            resultsPayload({
              run_id: RUN_ID_2,
              job_status: 'completed',
              test_outcome: 'passed',
              summary: 'Run two verified.',
              checks: [
                { name: 'pytest', outcome: 'passed', duration_ms: 100, message: 'ok' },
              ],
              metrics: {
                duration_ms: 100,
                checks_total: 1,
                checks_passed: 1,
                checks_failed: 0,
                checks_error: 0,
                findings_count: 0,
              },
            }),
          ),
          { status: 200 },
        );
      }
      if (url.endsWith('/findings') || url.endsWith('/ai-analysis')) {
        return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not ready' } }), { status: 404 });
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <Link to={`/run/${RUN_ID_2}`}>Switch to Run 2</Link>
        <Routes>
          <Route path="/run/:runId" element={<RunDetailPage />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(screen.getByText('Loading verification run')).toBeInTheDocument();

    // Switch while RUN_1 is still in flight
    fireEvent.click(screen.getByRole('link', { name: 'Switch to Run 2' }));
    expect(run1Aborted).toBe(true);

    expect(
      await screen.findByText('https://github.com/example-org/run-two-fresh'),
    ).toBeInTheDocument();
    expect(screen.getByText('Run two verified.')).toBeInTheDocument();

    // Late rejection from RUN_1 arrives after RUN_2 finished
    await act(async () => {
      rejectRun1Late(new Error('Late failure from RUN_1'));
      await Promise.resolve();
    });

    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(
      screen.getByText('https://github.com/example-org/run-two-fresh'),
    ).toBeInTheDocument();
    expect(screen.getByText('Run two verified.')).toBeInTheDocument();
  });
});
