import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { App } from '../App.tsx';
import { recordRecentRunId } from '../hooks/useRecentRuns.ts';

const RUN_1 = '550e8400-e29b-41d4-a716-446655440001';
const SHA = 'a1b2c3d4e5f60718293a4b5c6d7e8f9012345678';

describe('DashboardPage (/)', () => {
  it('shows loading state then empty state when backend is healthy and no runs are tracked', async () => {
    let resolveHealth!: (resp: Response) => void;
    vi.spyOn(globalThis, 'fetch').mockImplementation(
      () =>
        new Promise<Response>((resolve) => {
          resolveHealth = resolve;
        }),
    );

    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    );

    expect(screen.getByText('Loading dashboard')).toBeInTheDocument();

    resolveHealth(
      new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
        status: 200,
      }),
    );

    expect(
      await screen.findByText('No verification runs tracked in this session'),
    ).toBeInTheDocument();
    expect(screen.getByText('API: ok · DB: ok')).toBeInTheDocument();
  });

  it('shows disconnected state when backend is unreachable and recovers on retry', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
          status: 200,
        }),
      );

    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    );

    expect(
      await screen.findByText('Backend API or database unavailable'),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Recheck connection' }));

    expect(
      await screen.findByText('No verification runs tracked in this session'),
    ).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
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
        <App />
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
});
