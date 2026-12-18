import type { BoundedLogOutput } from '../domain/verification.ts';

const ANSI_ESCAPE_PATTERN = /\u001b\[[0-9;?]*[a-zA-Z]/g;
const CONTROL_CHAR_PATTERN = /[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g;

export const DEFAULT_MAX_LOG_LINES = 500;
export const DEFAULT_MAX_LOG_CHARS = 100_000;

/**
 * Normalizes untrusted runner log text for safe plain-text rendering.
 * Never parses or executes HTML; preserves literal `<` / `>` characters as text
 * while stripping terminal ANSI escape sequences and non-printable control bytes.
 */
export function sanitizeLogText(rawText: string): string {
  return rawText
    .replace(/\r\n?/g, '\n')
    .replace(ANSI_ESCAPE_PATTERN, '')
    .replace(CONTROL_CHAR_PATTERN, '');
}

/**
 * Bounds untrusted log output to a safe line and character budget for UI rendering.
 * Keeps the trailing lines (most recent output) when truncated.
 */
export function boundLogOutput(
  rawText: string,
  maxLines: number = DEFAULT_MAX_LOG_LINES,
  maxChars: number = DEFAULT_MAX_LOG_CHARS,
): BoundedLogOutput {
  const safeMaxLines = Math.max(1, maxLines);
  const safeMaxChars = Math.max(1, maxChars);

  const normalized = sanitizeLogText(rawText);
  if (normalized.length === 0) {
    return {
      text: '',
      truncated: false,
      lineCount: 0,
      maxLinesApplied: safeMaxLines,
    };
  }

  const lines = normalized.split('\n');
  let truncated = false;
  let boundedLines = lines;

  if (lines.length > safeMaxLines) {
    boundedLines = lines.slice(lines.length - safeMaxLines);
    truncated = true;
  }

  let joined = boundedLines.join('\n');
  if (joined.length > safeMaxChars) {
    joined = joined.slice(joined.length - safeMaxChars);
    truncated = true;
  }

  return {
    text: joined,
    truncated,
    lineCount: boundedLines.length,
    maxLinesApplied: safeMaxLines,
  };
}
