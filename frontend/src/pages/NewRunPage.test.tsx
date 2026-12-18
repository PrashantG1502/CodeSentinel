import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { App } from '../App.tsx';

const VALID_SHA = 'a1b2c3d4e5f60718293a4b5c6d7e8f9012345678';
const RUN_ID = '550e8400-e29b-41d4-a716-446655440000';

describe('NewRunPage (/run/new)', () => {
  it('validates repository URL and 40-char commit SHA before submitting', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith('/api/v1/auth/providers')) {
        return new Response(
          JSON.stringify({
            auth_required: false,
            session_authenticated: true,
            providers: { google: false, github: false },
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), { status: 200 });
    });

    render(
      <MemoryRouter initialEntries={['/run/new']}>
        <App />
      </MemoryRouter>,
    );

    fireEvent.change(await screen.findByLabelText(/Repository URL/i), {
      target: { value: 'https://user:secret@github.com/org/repo' },
    });
    fireEvent.change(screen.getByLabelText(/Pinned Commit SHA/i), {
      target: { value: 'abc1234' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Create Verification Run/i }));

    expect(
      screen.getByText(/must not contain embedded credentials/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/full 40-character hexadecimal Git SHA-1/i),
    ).toBeInTheDocument();
    const runPostCalls = fetchSpy.mock.calls.filter(
      ([url, init]) => String(url).endsWith('/api/v1/runs') && init?.method === 'POST',
    );
    expect(runPostCalls).toHaveLength(0);
  });

  it('prevents duplicate submissions while in flight, submits real contract payload, and navigates to /run/:runId', async () => {
    let resolvePost!: (resp: Response) => void;
    const postPromise = new Promise<Response>((resolve) => {
      resolvePost = resolve;
    });

    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
      const url = String(input);
      if (url.endsWith('/health')) {
        return Promise.resolve(
          new Response(JSON.stringify({ status: 'ok', database: 'ok' }), { status: 200 }),
        );
      }
      if (url.endsWith('/api/v1/auth/providers')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              auth_required: false,
              session_authenticated: true,
              providers: { google: false, github: false },
            }),
            { status: 200 },
          ),
        );
      }
      if (url.endsWith('/api/v1/runs') && init?.method === 'POST') {
        return postPromise;
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              run_id: RUN_ID,
              repo_url: 'https://github.com/example-org/codesentinel-sample',
              commit_sha: VALID_SHA,
              branch: 'main',
              job_status: 'queued',
              test_outcome: 'not_run',
              runner_id: null,
              error_code: null,
              error_message: null,
              created_at: '2026-12-16T09:00:00Z',
              claimed_at: null,
              started_at: null,
              last_heartbeat_at: null,
              completed_at: null,
              updated_at: '2026-12-16T09:00:00Z',
            }),
            { status: 200 },
          ),
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              run_id: RUN_ID,
              commit_sha: VALID_SHA,
              job_status: 'queued',
              test_outcome: 'not_run',
              summary: null,
              checks: [],
              findings: [],
              logs_excerpt: null,
              logs_truncated: false,
              metrics: null,
              started_at: null,
              completed_at: null,
            }),
            { status: 200 },
          ),
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={['/run/new']}>
        <App />
      </MemoryRouter>,
    );

    fireEvent.change(await screen.findByLabelText(/Repository URL/i), {
      target: { value: 'https://github.com/example-org/codesentinel-sample' },
    });
    fireEvent.change(screen.getByLabelText(/Pinned Commit SHA/i), {
      target: { value: VALID_SHA.toUpperCase() },
    });
    fireEvent.click(screen.getByLabelText('pytest'));

    const submitButton = screen.getByRole('button', {
      name: /Create Verification Run/i,
    });
    fireEvent.click(submitButton);
    fireEvent.click(submitButton);

    expect(
      screen.getByRole('button', { name: /Submitting Run.../i }),
    ).toBeDisabled();

    const postCalls = fetchMock.mock.calls.filter(
      ([url, init]) => String(url).endsWith('/api/v1/runs') && init?.method === 'POST',
    );
    expect(postCalls).toHaveLength(1);
    const sentBody = JSON.parse(String(postCalls[0][1]?.body));
    expect(sentBody).toEqual({
      repo_url: 'https://github.com/example-org/codesentinel-sample',
      commit_sha: VALID_SHA,
      checks_requested: ['pytest'],
      timeout_seconds: 60,
    });

    resolvePost(
      new Response(
        JSON.stringify({
          run_id: RUN_ID,
          commit_sha: VALID_SHA,
          job_status: 'queued',
          test_outcome: 'not_run',
          created_at: '2026-12-16T09:00:00Z',
        }),
        { status: 201 },
      ),
    );

    expect(
      await screen.findByRole('heading', { name: 'Verification Run Details' }),
    ).toBeInTheDocument();
    expect(await screen.findByText('Job: Queued')).toBeInTheDocument();
    expect(screen.getByText('Tests: Not run')).toBeInTheDocument();
  });

  it('displays backend validation error details and request_id honestly', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith('/health')) {
        return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), { status: 200 });
      }
      if (url.endsWith('/api/v1/auth/providers')) {
        return new Response(
          JSON.stringify({
            auth_required: false,
            session_authenticated: true,
            providers: { google: false, github: false },
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/api/v1/runs') && init?.method === 'POST') {
        return new Response(
          JSON.stringify({
            error: {
              code: 'VALIDATION_ERROR',
              message: 'Request validation failed.',
              details: [{ field: 'body.commit_sha', issue: 'Invalid SHA-1' }],
              request_id: 'req_12345',
            },
          }),
          { status: 422 },
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={['/run/new']}>
        <Routes>
          <Route path="*" element={<App />} />
        </Routes>
      </MemoryRouter>,
    );

    fireEvent.change(await screen.findByLabelText(/Repository URL/i), {
      target: { value: 'https://github.com/example-org/repo' },
    });
    fireEvent.change(screen.getByLabelText(/Pinned Commit SHA/i), {
      target: { value: VALID_SHA },
    });
    fireEvent.click(screen.getByRole('button', { name: /Create Verification Run/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('VALIDATION_ERROR');
    });
    expect(screen.getByText(/Invalid SHA-1/)).toBeInTheDocument();
    expect(screen.getByText(/Request ID: req_12345/)).toBeInTheDocument();
  });
});
