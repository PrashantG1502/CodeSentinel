import { useCallback, useState } from "react";

const RECENT_RUNS_KEY = "codesentinel.recent_run_ids";
const MAX_RECENT_RUNS = 10;

function readRecentRunIds(): string[] {
  try {
    const raw = window.localStorage.getItem(RECENT_RUNS_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((id): id is string => typeof id === "string" && id.length > 0);
  } catch {
    return [];
  }
}

function writeRecentRunIds(ids: string[]): void {
  try {
    window.localStorage.setItem(RECENT_RUNS_KEY, JSON.stringify(ids));
  } catch {
    // Ignore storage access errors
  }
}

export function recordRunId(runId: string): string[] {
  const cleaned = runId.trim();
  if (!cleaned) return readRecentRunIds();
  const next = [cleaned, ...readRecentRunIds().filter((id) => id !== cleaned)].slice(
    0,
    MAX_RECENT_RUNS
  );
  writeRecentRunIds(next);
  return next;
}

export function useRecentRuns() {
  const [runIds, setRunIds] = useState<string[]>(readRecentRunIds);

  const addRunId = useCallback((runId: string) => {
    setRunIds(recordRunId(runId));
  }, []);

  const removeRunId = useCallback((runId: string) => {
    setRunIds((prev) => {
      const next = prev.filter((id) => id !== runId);
      writeRecentRunIds(next);
      return next;
    });
  }, []);

  const clearRunIds = useCallback(() => {
    writeRecentRunIds([]);
    setRunIds([]);
  }, []);

  return { runIds, addRunId, removeRunId, clearRunIds };
}
