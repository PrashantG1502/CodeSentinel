import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { AiExplanationPanel } from './AiExplanationPanel.tsx';
import { FindingsList } from './FindingsList.tsx';
import { SafeLogViewer } from './SafeLogViewer.tsx';
import { TestCounts } from './TestCounts.tsx';

describe('TestCounts', () => {
  it('renders test counts and formatted duration', () => {
    render(
      <TestCounts
        counts={{ passed: 8, failed: 2, skipped: 1, total: 11 }}
        durationMs={2350}
      />,
    );

    expect(screen.getByText('8')).toBeInTheDocument();
    expect(screen.getByText('2')).toBeInTheDocument();
    expect(screen.getByText('1')).toBeInTheDocument();
    expect(screen.getByText('11')).toBeInTheDocument();
    expect(screen.getByText('2.4 s')).toBeInTheDocument();
  });

  it('renders dashes when counts are unavailable', () => {
    render(<TestCounts counts={null} />);
    expect(screen.getAllByText('—')).toHaveLength(4);
  });
});

describe('SafeLogViewer', () => {
  it('renders HTML-like payloads safely as literal plain text without executing or creating DOM nodes', () => {
    const xssPayload = '<script>window.__xss=1</script>\n<img src="x" onerror="alert(1)">';
    const { container } = render(<SafeLogViewer rawText={xssPayload} />);

    expect(container.querySelector('script')).toBeNull();
    expect(container.querySelector('img')).toBeNull();
    expect(screen.getByText(/<script>window\.__xss=1<\/script>/)).toBeInTheDocument();
    expect(screen.getByText(/<img src="x" onerror="alert\(1\)">/)).toBeInTheDocument();
  });

  it('displays truncation notice when logs exceed line bounds', () => {
    const lines = Array.from({ length: 6 }, (_, i) => `log line ${i + 1}`).join('\n');
    render(<SafeLogViewer rawText={lines} maxLines={3} />);

    expect(screen.getByText(/bounded to the most recent 3 lines/i)).toBeInTheDocument();
    expect(screen.getByText(/log line 6/)).toBeInTheDocument();
  });

  it('shows empty state when no log output exists', () => {
    render(<SafeLogViewer rawText="" />);
    expect(screen.getByText('No log output available')).toBeInTheDocument();
  });
});

describe('FindingsList', () => {
  it('renders findings with location, severity, and plain-text code snippet', () => {
    render(
      <FindingsList
        findings={[
          {
            id: 'f-1',
            severity: 'high',
            title: 'Null pointer dereference',
            ruleId: 'cs/null-check',
            message: 'User record may be undefined before reading id.',
            filePath: 'src/auth/session.py',
            line: 42,
            column: 9,
            snippet: 'return user.id  # <unsafe>',
            suggestion: 'Guard against None before accessing user.id.',
          },
        ]}
      />,
    );

    expect(screen.getByText('HIGH')).toBeInTheDocument();
    expect(screen.getByText('Null pointer dereference')).toBeInTheDocument();
    expect(screen.getByText('src/auth/session.py:42:9')).toBeInTheDocument();
    expect(screen.getByText(/return user\.id\s+# <unsafe>/)).toBeInTheDocument();
  });

  it('renders empty state when findings list is empty', () => {
    render(<FindingsList findings={[]} />);
    expect(screen.getByText('No findings reported')).toBeInTheDocument();
  });
});

describe('AiExplanationPanel', () => {
  it('shows unverified notice when explanation is missing', () => {
    render(<AiExplanationPanel explanation={null} />);
    expect(screen.getByText('AI explanation not yet available')).toBeInTheDocument();
  });

  it('shows loading and error states with retry', () => {
    const onRetry = vi.fn();
    const { rerender } = render(<AiExplanationPanel isLoading />);
    expect(screen.getByRole('status')).toHaveTextContent('Loading AI analysis');

    rerender(<AiExplanationPanel errorMessage="Backend timeout" onRetry={onRetry} />);
    expect(screen.getByRole('alert')).toHaveTextContent('Backend timeout');
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('renders explanation summary, root cause, and risk notes', () => {
    render(
      <AiExplanationPanel
        explanation={{
          summary: 'Parser failed on empty token stream.',
          rootCause: 'Missing guard at token index 0.',
          riskNotes: 'Could cause 500 responses on malformed inputs.',
          generatedAt: '2026-12-15T01:00:00Z',
        }}
      />,
    );

    expect(screen.getByText('Parser failed on empty token stream.')).toBeInTheDocument();
    expect(screen.getByText('Missing guard at token index 0.')).toBeInTheDocument();
    expect(screen.getByText('Could cause 500 responses on malformed inputs.')).toBeInTheDocument();
  });
});
