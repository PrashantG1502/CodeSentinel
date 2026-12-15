import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { DisconnectedState } from './DisconnectedState.tsx';
import { EmptyState } from './EmptyState.tsx';
import { ErrorState } from './ErrorState.tsx';
import { LoadingState } from './LoadingState.tsx';
import { UnverifiedState } from './UnverifiedState.tsx';

describe('Reusable state components', () => {
  it('renders LoadingState with status role', () => {
    render(<LoadingState title="Loading run" description="Fetching details" />);
    expect(screen.getByRole('status')).toHaveTextContent('Loading run');
  });

  it('renders EmptyState with optional action', () => {
    render(
      <EmptyState
        title="No runs"
        description="Start a run to inspect output."
        action={<button type="button">Action</button>}
      />,
    );
    expect(screen.getByText('No runs')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Action' })).toBeInTheDocument();
  });

  it('renders ErrorState and triggers retry callback', () => {
    const onRetry = vi.fn();
    render(<ErrorState description="Backend unreachable" onRetry={onRetry} />);

    expect(screen.getByRole('alert')).toHaveTextContent('Backend unreachable');
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('renders DisconnectedState and triggers recheck callback', () => {
    const onRetry = vi.fn();
    render(<DisconnectedState onRetry={onRetry} />);

    expect(screen.getByRole('alert')).toHaveTextContent('Local verification runner disconnected');
    fireEvent.click(screen.getByRole('button', { name: 'Recheck connection' }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('renders UnverifiedState honestly as non-passing warning status', () => {
    render(<UnverifiedState />);
    const panel = screen.getByRole('status');
    expect(panel).toHaveClass('cs-state-panel--warning');
    expect(panel).toHaveTextContent('must not be treated as passing');
  });
});
