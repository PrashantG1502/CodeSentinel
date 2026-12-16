import { useCallback, useEffect, useRef, useState } from 'react';
import { formatApiErrorMessage, isApiError } from '../api/errors.ts';

export type PollingViewState = 'idle' | 'loading' | 'refreshing' | 'ready' | 'error';

export interface UsePollingOptions<TData> {
  /** Changing this key resets state and starts a fresh fetch cycle. */
  pollKey: string | null | undefined;
  fetcher: (signal: AbortSignal) => Promise<TData>;
  shouldStop: (data: TData) => boolean;
  intervalMs?: number;
  enabled?: boolean;
  stopOnError?: boolean;
}

export interface UsePollingResult<TData> {
  data: TData | null;
  viewState: PollingViewState;
  error: unknown;
  errorMessage: string | null;
  isPolling: boolean;
  lastUpdatedAt: string | null;
  refresh: () => void;
}

const DEFAULT_INTERVAL_MS = 2500;
const MIN_INTERVAL_MS = 500;

export function usePolling<TData>({
  pollKey,
  fetcher,
  shouldStop,
  intervalMs = DEFAULT_INTERVAL_MS,
  enabled = true,
  stopOnError = true,
}: UsePollingOptions<TData>): UsePollingResult<TData> {
  const safeIntervalMs = Math.max(MIN_INTERVAL_MS, intervalMs);

  const [data, setData] = useState<TData | null>(null);
  const [viewState, setViewState] = useState<PollingViewState>('idle');
  const [error, setError] = useState<unknown>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isPolling, setIsPolling] = useState<boolean>(false);
  const [lastUpdatedAt, setLastUpdatedAt] = useState<string | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  const shouldStopRef = useRef(shouldStop);
  shouldStopRef.current = shouldStop;

  const dataRef = useRef<TData | null>(null);
  dataRef.current = data;

  const activeScopeKey = enabled && pollKey ? pollKey : null;
  const prevScopeKeyRef = useRef<string | null>(activeScopeKey);

  const refresh = useCallback(() => {
    setReloadNonce((n) => n + 1);
  }, []);

  useEffect(() => {
    const scopeChanged = prevScopeKeyRef.current !== activeScopeKey;
    prevScopeKeyRef.current = activeScopeKey;

    if (scopeChanged) {
      setData(null);
      dataRef.current = null;
      setLastUpdatedAt(null);
    }

    setError(null);
    setErrorMessage(null);

    if (!activeScopeKey) {
      setViewState('idle');
      setIsPolling(false);
      return;
    }

    let cancelled = false;
    let timerId: ReturnType<typeof setTimeout> | undefined;
    let activeController: AbortController | null = null;

    const scheduleNext = () => {
      if (cancelled) {
        return;
      }
      setIsPolling(true);
      timerId = setTimeout(() => {
        void executeFetch();
      }, safeIntervalMs);
    };

    const executeFetch = async () => {
      if (cancelled) {
        return;
      }

      if (timerId !== undefined) {
        clearTimeout(timerId);
        timerId = undefined;
      }

      activeController?.abort();
      const controller = new AbortController();
      activeController = controller;

      setViewState(dataRef.current === null ? 'loading' : 'refreshing');

      try {
        const nextData = await fetcherRef.current(controller.signal);
        if (cancelled || controller.signal.aborted) {
          return;
        }

        dataRef.current = nextData;
        setData(nextData);
        setError(null);
        setErrorMessage(null);
        setLastUpdatedAt(new Date().toISOString());
        setViewState('ready');

        if (shouldStopRef.current(nextData)) {
          setIsPolling(false);
          return;
        }

        scheduleNext();
      } catch (err) {
        if (
          cancelled ||
          controller.signal.aborted ||
          (isApiError(err) && err.kind === 'aborted') ||
          (err instanceof DOMException && err.name === 'AbortError')
        ) {
          return;
        }

        setError(err);
        setErrorMessage(formatApiErrorMessage(err));
        setViewState('error');

        if (stopOnError) {
          setIsPolling(false);
          return;
        }

        scheduleNext();
      }
    };

    void executeFetch();

    return () => {
      cancelled = true;
      if (timerId !== undefined) {
        clearTimeout(timerId);
      }
      activeController?.abort();
      setIsPolling(false);
    };
  }, [activeScopeKey, safeIntervalMs, stopOnError, reloadNonce]);

  return {
    data,
    viewState,
    error,
    errorMessage,
    isPolling,
    lastUpdatedAt,
    refresh,
  };
}
