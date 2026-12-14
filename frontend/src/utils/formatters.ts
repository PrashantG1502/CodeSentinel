export function shortCommitSha(sha: string | undefined | null, length = 7): string {
  if (!sha || sha.trim().length === 0) {
    return 'unpinned';
  }
  return sha.trim().slice(0, Math.max(4, length));
}

export function formatDurationMs(durationMs: number | undefined | null): string {
  if (durationMs === undefined || durationMs === null || !Number.isFinite(durationMs) || durationMs < 0) {
    return '—';
  }
  if (durationMs < 1000) {
    return `${Math.round(durationMs)} ms`;
  }
  const totalSeconds = durationMs / 1000;
  if (totalSeconds < 60) {
    return `${totalSeconds.toFixed(1)} s`;
  }
  const minutes = Math.floor(totalSeconds / 60);
  const remainingSeconds = Math.round(totalSeconds % 60);
  return `${minutes}m ${remainingSeconds}s`;
}

export function formatRunTimestamp(isoTimestamp: string | undefined | null): string {
  if (!isoTimestamp || isoTimestamp.trim().length === 0) {
    return '—';
  }
  const date = new Date(isoTimestamp);
  if (Number.isNaN(date.getTime())) {
    return isoTimestamp;
  }
  return date.toISOString().replace('T', ' ').replace(/\.\d{3}Z$/, ' UTC');
}
