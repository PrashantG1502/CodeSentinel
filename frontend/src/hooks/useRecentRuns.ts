import { useCallback, useState } from 'react';

const RECENT_RUNS_STORAGE_KEY = 'codesentinel.recent_run_ids';
const MAX_RECENT_RUN_IDS = 15;
const UUID_RE =
  /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/;

function readStoredRunIds(): string[] {
  try {
    const raw = window.localStorage.getItem(RECENT_RUNS_STORAGE_KEY);
    if (!raw) {
      return [];
    }
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed.filter(
      (item): item is string => typeof item === 'string' && UUID_RE.test(item),
    );
  } catch {
    return [];
  }
}

function writeStoredRunIds(ids: string[]): void {
  try {
    window.localStorage.setItem(RECENT_RUNS_STORAGE_KEY, JSON.stringify(ids));
  } catch {
    // Ignore storage access errors in restricted environments
  }
}

export function recordRecentRunId(runId: string): string[] {
  const cleaned = runId.trim();
  if (!UUID_RE.test(cleaned)) {
    return readStoredRunIds();
  }
  const next = [cleaned, ...readStoredRunIds().filter((id) => id !== cleaned)].slice(
    0,
    MAX_RECENT_RUN_IDS,
  );
  writeStoredRunIds(next);
  return next;
}

export const recordRunId = recordRecentRunId;

export function useRecentRuns() {
  const [runIds, setRunIds] = useState<string[]>(readStoredRunIds);

  const addRunId = useCallback((runId: string) => {
    setRunIds(recordRecentRunId(runId));
  }, []);

  const removeRunId = useCallback((runId: string) => {
    setRunIds((prev) => {
      const next = prev.filter((id) => id !== runId);
      writeStoredRunIds(next);
      return next;
    });
  }, []);

  const clearRunIds = useCallback(() => {
    setRunIds([]);
    writeStoredRunIds([]);
  }, []);

  return { runIds, addRunId, removeRunId, clearRunIds };
}
