import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { DemoProvider } from '../demo/DemoContext.tsx';
import { DashboardPage } from './DashboardPage.tsx';
import { recordRecentRunId } from '../hooks/useRecentRuns.ts';

const RUN_1 = '550e8400-e29b-41d4-a716-446655440001';
const RUN_2 = '550e8400-e29b-41d4-a716-446655440002';
const RUN_3 = '550e8400-e29b-41d4-a716-446655440003';
const SHA = 'a1b2c3d4e5f60718293a4b5c6d7e8f9012345678';
const SHA_2 = 'deadbeefcafebabe111122223333444455556666';
const SHA_3 = 'fedcba9876543210000099998888777766665555';

function makeRunStatus(
  runId: string,
  overrides: Record<string, unknown> = {},
) {
  return {
    run_id: runId,
    repo_url: 'https://github.com/example-org/repo',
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

describe('DashboardPage (/)', () => {
  it('shows loading state then empty state when backend is healthy and no runs are tracked', async () => {
    const healthResolvers: Array<(resp: Response) => void> = [];
    vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
      const url = String(input);
      if (url.includes('/api/v1/runs')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({ items: [], total: 0, limit: 10, offset: 0, has_more: false }),
            { status: 200 },
          ),
        );
      }
      if (url.endsWith('/health')) {
        return new Promise<Response>((resolve) => {
          healthResolvers.push(resolve);
        });
      }
      return Promise.resolve(new Response(JSON.stringify({}), { status: 404 }));
    });

    render(
      <MemoryRouter initialEntries={['/']}>
        <DashboardPage />
      </MemoryRouter>,
    );

    expect(screen.getByText('Loading dashboard')).toBeInTheDocument();

    for (const resolve of healthResolvers) {
      resolve(
        new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
          status: 200,
        }),
      );
    }

    expect(
      await screen.findByText('No recent verification runs'),
    ).toBeInTheDocument();
    expect(screen.getByText('API: ok · DB: ok')).toBeInTheDocument();
  });

  it('shows disconnected state when backend is unreachable and recovers on retry', async () => {
    let shouldFailHealth = true;
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith('/health')) {
        if (shouldFailHealth) {
          throw new TypeError('Failed to fetch');
        }
        return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
          status: 200,
        });
      }
      if (url.includes('/api/v1/runs')) {
        return new Response(
          JSON.stringify({ items: [], total: 0, limit: 10, offset: 0, has_more: false }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={['/']}>
        <DashboardPage />
      </MemoryRouter>,
    );

    expect(
      await screen.findByText('Backend API or database unavailable'),
    ).toBeInTheDocument();

    shouldFailHealth = false;
    fireEvent.click(screen.getByRole('button', { name: 'Recheck connection' }));

    expect(
      await screen.findByText('No recent verification runs'),
    ).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([u]) => String(u).includes('/api/v1/runs'))).toBe(true);
  });

  it('hydrates tracked runs from GET /api/v1/runs/{run_id} keeping job status and test outcome separate', async () => {
    recordRecentRunId(RUN_1);

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith('/health')) {
        return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
          status: 200,
        });
      }
      if (url.includes('/api/v1/runs?')) {
        return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not listed' } }), {
          status: 404,
        });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_1}`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_1,
            repo_url: 'https://github.com/example-org/repo',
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
          }),
          { status: 200 },
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={['/']}>
        <DashboardPage />
      </MemoryRouter>,
    );

    expect(
      await screen.findByText('https://github.com/example-org/repo'),
    ).toBeInTheDocument();
    expect(screen.getByText('Job: Completed')).toBeInTheDocument();
    expect(screen.getByText('Tests: Failed')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'View' })).toHaveAttribute(
      'href',
      `/run/${RUN_1}`,
    );
  });

  it('preserves hydrated runs and warns clearly when another tracked run returns 404', async () => {
    recordRecentRunId(RUN_2);
    recordRecentRunId(RUN_1);

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith('/health')) {
        return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
          status: 200,
        });
      }
      if (url.includes('/api/v1/runs?')) {
        return new Response(JSON.stringify({}), { status: 404 });
      }
      if (url.endsWith('/api/v1/auth/providers')) {
        return new Response(JSON.stringify({}), { status: 404 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_1}`)) {
        return new Response(
          JSON.stringify(
            makeRunStatus(RUN_1, {
              repo_url: 'https://github.com/example-org/healthy-repo',
              job_status: 'completed',
              test_outcome: 'passed',
            }),
          ),
          { status: 200 },
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_2}`)) {
        return new Response(
          JSON.stringify({
            error: {
              code: 'NOT_FOUND',
              message: `Verification run ${RUN_2} was not found.`,
              details: [],
              request_id: 'req_missing_2',
            },
          }),
          { status: 404 },
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={['/']}>
        <DashboardPage />
      </MemoryRouter>,
    );

    expect(
      await screen.findByText('https://github.com/example-org/healthy-repo'),
    ).toBeInTheDocument();
    const warning = screen.getByRole('alert', {
      name: 'Partial run hydration warning',
    });
    expect(warning).toHaveTextContent('1 of 2 tracked runs could not be loaded');
    expect(warning).toHaveTextContent('Not found (HTTP 404)');
    expect(warning).toHaveTextContent(`550e8400...`);
  });

  it('surfaces partial 500 failure, disables Retry while in flight, and recovers run on retry', async () => {
    recordRecentRunId(RUN_2);
    recordRecentRunId(RUN_1);

    let run2Calls = 0;
    let resolveRetryRun2!: (resp: Response) => void;

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith('/health')) {
        return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
          status: 200,
        });
      }
      if (url.includes('/api/v1/runs?')) {
        return new Response(JSON.stringify({}), { status: 404 });
      }
      if (url.endsWith('/api/v1/auth/providers')) {
        return new Response(JSON.stringify({}), { status: 404 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_1}`)) {
        return new Response(
          JSON.stringify(
            makeRunStatus(RUN_1, {
              repo_url: 'https://github.com/example-org/alpha-repo',
              job_status: 'completed',
              test_outcome: 'passed',
            }),
          ),
          { status: 200 },
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_2}`)) {
        run2Calls += 1;
        if (run2Calls === 1) {
          return new Response(
            JSON.stringify({
              error: {
                code: 'INTERNAL_ERROR',
                message: 'Temporary storage timeout.',
                details: [],
                request_id: 'req_500_2',
              },
            }),
            { status: 500 },
          );
        }
        return new Promise<Response>((resolve) => {
          resolveRetryRun2 = resolve;
        });
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={['/']}>
        <DashboardPage />
      </MemoryRouter>,
    );

    expect(
      await screen.findByText('https://github.com/example-org/alpha-repo'),
    ).toBeInTheDocument();
    const warning = screen.getByRole('alert', {
      name: 'Partial run hydration warning',
    });
    expect(warning).toHaveTextContent('Temporary server error');
    expect(warning).toHaveTextContent('Temporary storage timeout.');

    const retryBtn = screen.getByRole('button', { name: 'Retry failed runs' });
    fireEvent.click(retryBtn);

    const pendingBtn = await screen.findByRole('button', {
      name: 'Retrying failed runs...',
    });
    expect(pendingBtn).toBeDisabled();

    resolveRetryRun2(
      new Response(
        JSON.stringify(
          makeRunStatus(RUN_2, {
            repo_url: 'https://github.com/example-org/recovered-beta',
            commit_sha: SHA_2,
            job_status: 'completed',
            test_outcome: 'failed',
          }),
        ),
        { status: 200 },
      ),
    );

    expect(
      await screen.findByText('https://github.com/example-org/recovered-beta'),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('alert', { name: 'Partial run hydration warning' }),
    ).not.toBeInTheDocument();
  });

  it('displays consolidated error without duplicate banners or empty state when all tracked runs fail', async () => {
    recordRecentRunId(RUN_2);
    recordRecentRunId(RUN_1);

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith('/health')) {
        return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
          status: 200,
        });
      }
      if (url.includes('/api/v1/runs?')) {
        return new Response(JSON.stringify({}), { status: 404 });
      }
      if (url.endsWith('/api/v1/auth/providers')) {
        return new Response(JSON.stringify({}), { status: 404 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_1}`)) {
        return new Response(
          JSON.stringify({
            error: {
              code: 'NOT_FOUND',
              message: 'Run 1 missing.',
              details: [],
              request_id: 'req_404_1',
            },
          }),
          { status: 404 },
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_2}`)) {
        return new Response(
          JSON.stringify({
            error: {
              code: 'SERVER_ERROR',
              message: 'Run 2 server error.',
              details: [],
              request_id: 'req_500_2',
            },
          }),
          { status: 500 },
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={['/']}>
        <DashboardPage />
      </MemoryRouter>,
    );

    const alerts = await screen.findAllByRole('alert');
    expect(alerts).toHaveLength(1);
    expect(alerts[0]).toHaveTextContent(
      'Failed to hydrate tracked verification runs',
    );
    expect(alerts[0]).toHaveTextContent('Not found (HTTP 404)');
    expect(alerts[0]).toHaveTextContent('Temporary server error');
    expect(
      screen.queryByText('No verification runs tracked in this session'),
    ).not.toBeInTheDocument();
  });

  it('filters runs by search query, job status, and test outcome, and clears history after confirmation', async () => {
    recordRecentRunId(RUN_3);
    recordRecentRunId(RUN_2);
    recordRecentRunId(RUN_1);

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith('/health')) {
        return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
          status: 200,
        });
      }
      if (url.includes('/api/v1/runs?')) {
        return new Response(JSON.stringify({}), { status: 404 });
      }
      if (url.endsWith('/api/v1/auth/providers')) {
        return new Response(JSON.stringify({}), { status: 404 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_1}`)) {
        return new Response(
          JSON.stringify(
            makeRunStatus(RUN_1, {
              repo_url: 'https://github.com/org/payments-api',
              commit_sha: SHA,
              job_status: 'completed',
              test_outcome: 'passed',
            }),
          ),
          { status: 200 },
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_2}`)) {
        return new Response(
          JSON.stringify(
            makeRunStatus(RUN_2, {
              repo_url: 'https://github.com/org/auth-service',
              commit_sha: SHA_2,
              job_status: 'completed',
              test_outcome: 'failed',
            }),
          ),
          { status: 200 },
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_3}`)) {
        return new Response(
          JSON.stringify(
            makeRunStatus(RUN_3, {
              repo_url: 'https://github.com/org/worker-cli',
              commit_sha: SHA_3,
              job_status: 'running',
              test_outcome: 'not_run',
            }),
          ),
          { status: 200 },
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={['/']}>
        <DashboardPage />
      </MemoryRouter>,
    );

    expect(
      await screen.findByText('https://github.com/org/payments-api'),
    ).toBeInTheDocument();

    const searchInput = screen.getByLabelText('Search tracked runs');
    const jobSelect = screen.getByLabelText('Filter runs by job status');
    const outcomeSelect = screen.getByLabelText('Filter runs by test outcome');

    // Search by repository
    fireEvent.change(searchInput, { target: { value: 'payments-api' } });
    expect(screen.getByText('https://github.com/org/payments-api')).toBeInTheDocument();
    expect(screen.queryByText('https://github.com/org/auth-service')).not.toBeInTheDocument();
    expect(screen.getByText('Recent Runs (1 of 3)')).toBeInTheDocument();

    // Search by commit SHA
    fireEvent.change(searchInput, { target: { value: SHA_2.slice(0, 12) } });
    expect(screen.getByText('https://github.com/org/auth-service')).toBeInTheDocument();
    expect(screen.queryByText('https://github.com/org/payments-api')).not.toBeInTheDocument();

    // Search by run ID
    fireEvent.change(searchInput, { target: { value: RUN_3 } });
    expect(screen.getByText('https://github.com/org/worker-cli')).toBeInTheDocument();

    // Clear search and filter by job_status
    fireEvent.change(searchInput, { target: { value: '' } });
    fireEvent.change(jobSelect, { target: { value: 'running' } });
    expect(screen.getByText('https://github.com/org/worker-cli')).toBeInTheDocument();
    expect(screen.queryByText('https://github.com/org/payments-api')).not.toBeInTheDocument();

    // Filter by test_outcome (combined -> empty filter state + Reset filters)
    fireEvent.change(outcomeSelect, { target: { value: 'passed' } });
    expect(
      screen.getByText('No tracked runs match the selected filters'),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Reset filters' }));
    expect(screen.getByText('Recent Runs (3)')).toBeInTheDocument();

    // Filter by test_outcome alone
    fireEvent.change(outcomeSelect, { target: { value: 'failed' } });
    expect(screen.getByText('https://github.com/org/auth-service')).toBeInTheDocument();
    expect(screen.queryByText('https://github.com/org/payments-api')).not.toBeInTheDocument();

    // Clear session history with confirmation
    fireEvent.click(screen.getByRole('button', { name: 'Clear session history' }));
    const confirmRegion = screen.getByRole('region', {
      name: 'Confirm clear session history',
    });
    expect(confirmRegion).toHaveTextContent('Clear all 3 locally tracked verification runs');

    // Cancel keeps history intact
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(screen.getByText('https://github.com/org/auth-service')).toBeInTheDocument();

    // Confirm clears history and renders empty state
    fireEvent.click(screen.getByRole('button', { name: 'Clear session history' }));
    fireEvent.click(screen.getByRole('button', { name: 'Confirm clear' }));
    expect(
      await screen.findByText('No verification runs tracked in this session'),
    ).toBeInTheDocument();
  });

  it('preserves active filters and pagination offset on Refresh', async () => {
    const requestedUrls: string[] = [];

    vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith('/health')) {
        return Promise.resolve(
          new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
            status: 200,
          }),
        );
      }
      if (url.includes('/api/v1/auth/providers')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              auth_required: false,
              providers: { google: false, github: false },
              session_authenticated: false,
            }),
            { status: 200 },
          ),
        );
      }
      if (url.includes('/api/v1/runs')) {
        requestedUrls.push(url);
        const parsed = new URL(url, 'http://localhost');
        const jobStatus = parsed.searchParams.get('job_status') ?? '';
        const testOutcome = parsed.searchParams.get('test_outcome') ?? '';
        const offset = Number(parsed.searchParams.get('offset') ?? '0');

        const repoUrl =
          jobStatus === 'failed' && testOutcome === 'error'
            ? 'https://github.com/org/filtered-both'
            : jobStatus === 'failed'
              ? 'https://github.com/org/filtered-job'
              : testOutcome === 'passed'
                ? 'https://github.com/org/filtered-outcome'
                : offset === 10
                  ? 'https://github.com/org/page-two'
                  : 'https://github.com/org/page-one';

        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: [
                makeRunStatus(offset === 10 ? RUN_2 : RUN_1, {
                  repo_url: repoUrl,
                  job_status: jobStatus || 'completed',
                  test_outcome: testOutcome || 'failed',
                }),
              ],
              total: offset === 10 || (!jobStatus && !testOutcome) ? 15 : 1,
              limit: 10,
              offset,
              has_more: offset === 0 && !jobStatus && !testOutcome,
            }),
            { status: 200 },
          ),
        );
      }
      return Promise.resolve(new Response(JSON.stringify({}), { status: 404 }));
    });

    render(
      <MemoryRouter initialEntries={['/']}>
        <DashboardPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('https://github.com/org/page-one')).toBeInTheDocument();

    // Advance to page 2 (offset=10) and click Refresh -> must keep offset=10
    fireEvent.click(screen.getByRole('button', { name: 'Next' }));
    expect(await screen.findByText('https://github.com/org/page-two')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));
    expect(await screen.findByText('https://github.com/org/page-two')).toBeInTheDocument();
    expect(requestedUrls[requestedUrls.length - 1]).toContain('offset=10');

    // Filter by job_status=failed and click Refresh -> must preserve job_status=failed & offset=0
    fireEvent.change(screen.getByLabelText('Filter runs by job status'), {
      target: { value: 'failed' },
    });
    expect(await screen.findByText('https://github.com/org/filtered-job')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));
    expect(await screen.findByText('https://github.com/org/filtered-job')).toBeInTheDocument();
    expect(requestedUrls[requestedUrls.length - 1]).toContain('job_status=failed');
    expect(requestedUrls[requestedUrls.length - 1]).toContain('offset=0');

    // Filter by test_outcome=passed alone and click Refresh -> must preserve test_outcome=passed
    fireEvent.change(screen.getByLabelText('Filter runs by job status'), {
      target: { value: 'all' },
    });
    expect(await screen.findByText('https://github.com/org/page-one')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Filter runs by test outcome'), {
      target: { value: 'passed' },
    });
    expect(await screen.findByText('https://github.com/org/filtered-outcome')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));
    expect(await screen.findByText('https://github.com/org/filtered-outcome')).toBeInTheDocument();
    expect(requestedUrls[requestedUrls.length - 1]).toContain('test_outcome=passed');

    // Filter by both job_status=failed and test_outcome=error and click Refresh -> preserves both
    fireEvent.change(screen.getByLabelText('Filter runs by job status'), {
      target: { value: 'failed' },
    });
    expect(await screen.findByText('https://github.com/org/filtered-job')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Filter runs by test outcome'), {
      target: { value: 'error' },
    });
    expect(await screen.findByText('https://github.com/org/filtered-both')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));
    expect(await screen.findByText('https://github.com/org/filtered-both')).toBeInTheDocument();
    expect(requestedUrls[requestedUrls.length - 1]).toContain('job_status=failed');
    expect(requestedUrls[requestedUrls.length - 1]).toContain('test_outcome=error');
  });

  it('shows Demo Mode sample KPIs, outcome donut, 24h chart, and expandable run summary without real API calls', async () => {
    window.sessionStorage.setItem('codesentinel.demo_mode', '1');
    const fetchSpy = vi.spyOn(globalThis, 'fetch');

    render(
      <MemoryRouter initialEntries={['/']}>
        <DemoProvider>
          <DashboardPage />
        </DemoProvider>
      </MemoryRouter>,
    );

    expect(screen.getByText('128')).toBeInTheDocument();
    expect(screen.getByText('87%')).toBeInTheDocument();
    expect(screen.getByText('6')).toBeInTheDocument();
    expect(screen.getByText('1m 42s')).toBeInTheDocument();

    expect(
      screen.getByRole('img', { name: /Verification outcomes: 1 Passed, 1 Failed, 2 Unverified/i }),
    ).toBeInTheDocument();
    expect(screen.getByRole('region', { name: '24-hour verification activity' })).toBeInTheDocument();

    const summaryButtons = screen.getAllByRole('button', { name: /Summary/i });
    expect(summaryButtons.length).toBeGreaterThan(0);
    fireEvent.click(summaryButtons[0]);
    expect(
      screen.getByText(/Sample Demo Run: 2 of 3 checks passed, 1 failed/i),
    ).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();

    window.sessionStorage.clear();
  });

  it('displays Unavailable for missing backend KPIs and expands real run summary metadata', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith('/health')) {
        return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), { status: 200 });
      }
      if (url.includes('/api/v1/runs')) {
        return new Response(
          JSON.stringify({
            items: [makeRunStatus(RUN_1, { job_status: 'completed', test_outcome: 'failed' })],
            total: 1,
            limit: 10,
            offset: 0,
            has_more: false,
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={['/']}>
        <DashboardPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('Unavailable')).toBeInTheDocument();
    expect(screen.getByText('Job: Completed')).toBeInTheDocument();
    expect(screen.getByText('Tests: Failed')).toBeInTheDocument();

    const summaryBtn = screen.getByRole('button', { name: /Summary/i });
    fireEvent.click(summaryBtn);
    expect(screen.getByText('local-runner-01')).toBeInTheDocument();
  });
});
