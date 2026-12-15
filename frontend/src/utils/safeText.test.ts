import { describe, expect, it } from 'vitest';
import { formatDurationMs, formatRunTimestamp, shortCommitSha } from './formatters.ts';
import { boundLogOutput, sanitizeLogText } from './safeText.ts';

describe('safeText utilities', () => {
  it('preserves HTML-like strings literally as text while stripping ANSI escapes', () => {
    const raw = '\u001b[31mERROR\u001b[0m <script>alert("xss")</script>\r\n<img src=x onerror=alert(1)>';
    const sanitized = sanitizeLogText(raw);

    expect(sanitized).toBe('ERROR <script>alert("xss")</script>\n<img src=x onerror=alert(1)>');
  });

  it('bounds excessive log lines and keeps the trailing lines', () => {
    const raw = Array.from({ length: 10 }, (_, idx) => `line-${idx + 1}`).join('\n');
    const bounded = boundLogOutput(raw, 4, 10_000);

    expect(bounded.truncated).toBe(true);
    expect(bounded.lineCount).toBe(4);
    expect(bounded.text).toBe('line-7\nline-8\nline-9\nline-10');
  });
});

describe('formatters', () => {
  it('formats commit SHA, duration, and timestamps cleanly', () => {
    expect(shortCommitSha('a1b2c3d4e5f6')).toBe('a1b2c3d');
    expect(shortCommitSha(undefined)).toBe('unpinned');

    expect(formatDurationMs(420)).toBe('420 ms');
    expect(formatDurationMs(2350)).toBe('2.4 s');
    expect(formatDurationMs(125000)).toBe('2m 5s');
    expect(formatDurationMs(undefined)).toBe('—');

    expect(formatRunTimestamp('2026-12-15T01:00:00.000Z')).toBe('2026-12-15 01:00:00 UTC');
    expect(formatRunTimestamp('')).toBe('—');
  });
});
