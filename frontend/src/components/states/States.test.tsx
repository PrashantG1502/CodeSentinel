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

  it('renders ErrorState and triggers retry callback unless disabled', () => {
    const onRetry = vi.fn();
    const { rerender } = render(
      <ErrorState description="Backend unreachable" onRetry={onRetry} />,
    );

    expect(screen.getByRole('alert')).toHaveTextContent('Backend unreachable');
    const enabledBtn = screen.getByRole('button', { name: 'Retry' });
    expect(enabledBtn).toBeEnabled();
    fireEvent.click(enabledBtn);
    expect(onRetry).toHaveBeenCalledTimes(1);

    rerender(
      <ErrorState
        description="Backend unreachable"
        onRetry={onRetry}
        retryDisabled
      />,
    );
    const disabledBtn = screen.getByRole('button', { name: 'Retrying...' });
    expect(disabledBtn).toBeDisabled();
    expect(disabledBtn).toHaveAttribute('aria-busy', 'true');
    fireEvent.click(disabledBtn);
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('renders DisconnectedState and triggers recheck callback unless disabled', () => {
    const onRetry = vi.fn();
    const { rerender } = render(<DisconnectedState onRetry={onRetry} />);

    expect(screen.getByRole('alert')).toHaveTextContent(
      'Local verification runner disconnected',
    );
    const enabledBtn = screen.getByRole('button', { name: 'Recheck connection' });
    expect(enabledBtn).toBeEnabled();
    fireEvent.click(enabledBtn);
    expect(onRetry).toHaveBeenCalledTimes(1);

    rerender(<DisconnectedState onRetry={onRetry} retryDisabled />);
    const disabledBtn = screen.getByRole('button', {
      name: 'Rechecking connection...',
    });
    expect(disabledBtn).toBeDisabled();
    expect(disabledBtn).toHaveAttribute('aria-busy', 'true');
    fireEvent.click(disabledBtn);
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('renders UnverifiedState honestly as non-passing warning status', () => {
    render(<UnverifiedState />);
    const panel = screen.getByRole('status');
    expect(panel).toHaveClass('cs-state-panel--warning');
    expect(panel).toHaveTextContent('must not be treated as passing');
  });
});
