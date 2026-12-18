import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import type { FindingStatus, PersistedFinding, RunListResponse, RunStatusResponse } from "../types/contracts";
import {
  DEMO_FINDINGS_INITIAL,
  DEMO_RUN_LIST,
  DEMO_RUN_STATUS_MAP,
} from "./demoData";

type RunListItem = RunListResponse["items"][number];

const DEMO_STORAGE_KEY = "codesentinel.demo_mode";

function readDemoFlag(): boolean {
  try {
    return window.sessionStorage.getItem(DEMO_STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

export interface DemoContextValue {
  isDemoMode: boolean;
  demoRuns: RunListItem[];
  demoRunStatuses: Record<string, RunStatusResponse>;
  demoFindings: PersistedFinding[];
  enterDemoMode: () => void;
  exitDemoMode: () => void;
  updateDemoFinding: (findingId: string, status: FindingStatus, note: string | null) => PersistedFinding | null;
  cancelDemoRun: (runId: string) => void;
}

const DemoContext = createContext<DemoContextValue | null>(null);

export function DemoProvider({ children }: { children: ReactNode }) {
  const [isDemoMode, setIsDemoMode] = useState<boolean>(readDemoFlag);
  const [demoRuns, setDemoRuns] = useState<RunListItem[]>(DEMO_RUN_LIST);
  const [demoRunStatuses, setDemoRunStatuses] = useState<Record<string, RunStatusResponse>>(
    DEMO_RUN_STATUS_MAP
  );
  const [demoFindings, setDemoFindings] = useState<PersistedFinding[]>(DEMO_FINDINGS_INITIAL);

  const enterDemoMode = useCallback(() => {
    try {
      window.sessionStorage.setItem(DEMO_STORAGE_KEY, "1");
    } catch {
      // Ignore storage failures
    }
    setDemoRuns(DEMO_RUN_LIST);
    setDemoRunStatuses(DEMO_RUN_STATUS_MAP);
    setDemoFindings(DEMO_FINDINGS_INITIAL);
    setIsDemoMode(true);
  }, []);

  const exitDemoMode = useCallback(() => {
    try {
      window.sessionStorage.removeItem(DEMO_STORAGE_KEY);
    } catch {
      // Ignore storage failures
    }
    setIsDemoMode(false);
  }, []);

  const updateDemoFinding = useCallback(
    (findingId: string, status: FindingStatus, note: string | null): PersistedFinding | null => {
      let updatedItem: PersistedFinding | null = null;
      setDemoFindings((prev) =>
        prev.map((item) => {
          if (item.finding_id !== findingId) {
            return item;
          }
          updatedItem = {
            ...item,
            status,
            resolution_note: note,
            updated_at: "2026-12-18T11:45:00Z",
          };
          return updatedItem;
        })
      );
      return updatedItem;
    },
    []
  );

  const cancelDemoRun = useCallback((runId: string) => {
    const nowIso = "2026-12-18T11:46:00Z";
    setDemoRuns((prev) =>
      prev.map((r) =>
        r.run_id === runId
          ? { ...r, job_status: "cancelled", test_outcome: "unverified", completed_at: nowIso }
          : r
      )
    );
    setDemoRunStatuses((prev) => {
      const existing = prev[runId];
      if (!existing) return prev;
      return {
        ...prev,
        [runId]: {
          ...existing,
          job_status: "cancelled",
          test_outcome: "unverified",
          error_code: "DEMO_CANCELLED",
          error_message: "Simulated cancellation in Demo Mode (no backend mutation sent).",
          completed_at: nowIso,
          updated_at: nowIso,
        },
      };
    });
  }, []);

  return (
    <DemoContext.Provider
      value={{
        isDemoMode,
        demoRuns,
        demoRunStatuses,
        demoFindings,
        enterDemoMode,
        exitDemoMode,
        updateDemoFinding,
        cancelDemoRun,
      }}
    >
      {children}
    </DemoContext.Provider>
  );
}

export function useOptionalDemo(): DemoContextValue | null {
  return useContext(DemoContext);
}

export function useDemo(): DemoContextValue {
  const ctx = useContext(DemoContext);
  if (!ctx) {
    throw new Error("useDemo must be used within DemoProvider");
  }
  return ctx;
}
