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

  it('strips ANSI escapes and control characters while preserving readable logs and bounding long lines', () => {
    const ordinaryAndAnsi =
      '\u001b[32mPASSED\u001b[0m tests/test_auth.py::test_login\u0007\nAssertionError: expected <Token> != None';
    const { rerender } = render(<SafeLogViewer rawText={ordinaryAndAnsi} />);

    expect(screen.getByText(/PASSED tests\/test_auth\.py::test_login/)).toBeInTheDocument();
    expect(screen.getByText(/AssertionError: expected <Token> != None/)).toBeInTheDocument();

    const longLine = `${'a'.repeat(120)}TAIL_SEGMENT`;
    rerender(<SafeLogViewer rawText={longLine} maxChars={40} />);
    expect(screen.getByText(/TAIL_SEGMENT/)).toBeInTheDocument();
    expect(screen.getByText(/Log output is bounded/i)).toBeInTheDocument();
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

  it('filters findings by severity, shows empty-filter reset, and opens detail modal with safe evidence', () => {
    render(
      <FindingsList
        findings={[
          {
            id: 'f-high',
            severity: 'high',
            title: 'Unsanitized SQL query',
            ruleId: 'cs/sql-injection',
            category: 'security',
            message: 'User input concatenated into SQL <script>alert(1)</script>.',
            filePath: 'src/db.py',
            line: 18,
            column: 4,
            snippet: 'cursor.execute(f"SELECT * FROM users WHERE id={uid}")',
            suggestion: 'Use parameterized queries.',
          },
          {
            id: 'f-low',
            severity: 'low',
            title: 'Unused import',
            ruleId: 'ruff/F401',
            message: 'Module os imported but unused.',
            filePath: 'src/app.py',
            line: 2,
          },
        ]}
      />,
    );

    expect(screen.getByLabelText('Filter findings by status')).toBeDisabled();

    fireEvent.change(screen.getByLabelText('Filter findings by severity'), {
      target: { value: 'high' },
    });
    expect(screen.getByText('Unsanitized SQL query')).toBeInTheDocument();
    expect(screen.queryByText('Unused import')).not.toBeInTheDocument();
    expect(screen.getByText('1 of 2 findings')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Filter findings by severity'), {
      target: { value: 'critical' },
    });
    expect(screen.getByText('No findings match the selected filters')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Reset filters' }));
    expect(screen.getByText('Unused import')).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole('button', { name: 'Inspect' })[0]);
    const dialog = screen.getByRole('dialog');
    expect(dialog).toHaveTextContent('Unsanitized SQL query');
    expect(dialog).toHaveTextContent('src/db.py:18:4');
    expect(dialog).toHaveTextContent('Use parameterized queries.');
    expect(dialog).toHaveTextContent(/Triage actions .* unavailable/i);

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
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

  it('renders explanation summary, root cause, and risk notes with advisory distinction', () => {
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

    expect(screen.getByText('Advisory only')).toBeInTheDocument();
    expect(screen.getByText(/Advisory AI analysis — treat suggestions as unverified guidance/i)).toBeInTheDocument();
    expect(screen.getByText('Parser failed on empty token stream.')).toBeInTheDocument();
    expect(screen.getByText('Missing guard at token index 0.')).toBeInTheDocument();
    expect(screen.getByText('Could cause 500 responses on malformed inputs.')).toBeInTheDocument();
  });

  it('handles pending and empty AI analysis states distinctly', () => {
    const { rerender } = render(<AiExplanationPanel availability="pending" />);
    expect(screen.getByText('AI analysis pending')).toBeInTheDocument();

    rerender(<AiExplanationPanel availability="empty" />);
    expect(screen.getByText('No AI analysis returned')).toBeInTheDocument();
  });
});
