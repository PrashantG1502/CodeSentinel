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

interface ScopedData<TData> {
  scopeKey: string;
  value: TData;
}

interface ScopedError {
  scopeKey: string;
  error: unknown;
  message: string;
}

export function usePolling<TData>({
  pollKey,
  fetcher,
  shouldStop,
  intervalMs = DEFAULT_INTERVAL_MS,
  enabled = true,
  stopOnError = true,
}: UsePollingOptions<TData>): UsePollingResult<TData> {
  const safeIntervalMs = Math.max(MIN_INTERVAL_MS, intervalMs);

  const [dataState, setDataState] = useState<ScopedData<TData> | null>(null);
  const [viewState, setViewState] = useState<PollingViewState>('idle');
  const [errorState, setErrorState] = useState<ScopedError | null>(null);
  const [isPolling, setIsPolling] = useState<boolean>(false);
  const [lastUpdatedState, setLastUpdatedState] = useState<{
    scopeKey: string;
    timestamp: string;
  } | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  const shouldStopRef = useRef(shouldStop);
  shouldStopRef.current = shouldStop;

  const activeScopeKey = enabled && pollKey ? pollKey : null;
  const scopedData =
    activeScopeKey && dataState?.scopeKey === activeScopeKey ? dataState.value : null;
  const scopedError =
    activeScopeKey && errorState?.scopeKey === activeScopeKey ? errorState : null;
  const scopedUpdatedAt =
    activeScopeKey && lastUpdatedState?.scopeKey === activeScopeKey
      ? lastUpdatedState.timestamp
      : null;

  const dataRef = useRef<TData | null>(null);
  dataRef.current = scopedData;

  const refresh = useCallback(() => {
    setReloadNonce((n) => n + 1);
  }, []);

  useEffect(() => {
    setErrorState(null);

    if (!activeScopeKey) {
      setDataState(null);
      dataRef.current = null;
      setLastUpdatedState(null);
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
        setDataState({ scopeKey: activeScopeKey, value: nextData });
        setErrorState(null);
        setLastUpdatedState({
          scopeKey: activeScopeKey,
          timestamp: new Date().toISOString(),
        });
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

        if (isApiError(err) && err.statusCode === 404) {
          dataRef.current = null;
          setDataState(null);
          setLastUpdatedState(null);
        }

        setErrorState({
          scopeKey: activeScopeKey,
          error: err,
          message: formatApiErrorMessage(err),
        });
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

  const effectiveViewState: PollingViewState = !activeScopeKey
    ? 'idle'
    : scopedData || scopedError
      ? viewState
      : 'loading';

  return {
    data: scopedData,
    viewState: effectiveViewState,
    error: scopedError?.error ?? null,
    errorMessage: scopedError?.message ?? null,
    isPolling,
    lastUpdatedAt: scopedUpdatedAt,
    refresh,
  };
}
