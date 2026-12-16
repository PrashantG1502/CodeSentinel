import { act, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { App } from '../App.tsx';

const RUN_ID = '550e8400-e29b-41d4-a716-446655440000';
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
        <App />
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
        <App />
      </MemoryRouter>,
    );

    expect(await screen.findByText('Job: Completed')).toBeInTheDocument();
    expect(screen.getByText('Tests: Failed')).toBeInTheDocument();
    expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(4);
  });

  it('rejects malformed run IDs and displays backend 404 errors honestly', async () => {
    const { unmount } = render(
      <MemoryRouter initialEntries={['/run/not-a-uuid']}>
        <App />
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
        <App />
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
        <App />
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
    expect(
      screen.getByText('AI analysis unavailable on current backend contract'),
    ).toBeInTheDocument();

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
        <App />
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
});
