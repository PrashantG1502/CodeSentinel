import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from "lucide-react";
import "./Toast.css";

export type ToastTone = "info" | "success" | "warning" | "error";

export interface ToastInput {
  tone: ToastTone;
  message: string;
  title?: string;
  /** Auto-dismiss delay in milliseconds. Set to 0 to keep open until dismissed. */
  durationMs?: number;
}

interface ToastItem extends ToastInput {
  id: string;
  durationMs: number;
}

export interface ToastContextValue {
  notify: (input: ToastInput) => string;
  dismiss: (id: string) => void;
  clearAll: () => void;
}

const DEFAULT_DURATION_MS = 4500;
const DEFAULT_ERROR_DURATION_MS = 6500;
const MAX_VISIBLE_TOASTS = 4;

const TONE_ICON: Record<ToastTone, typeof Info> = {
  info: Info,
  success: CheckCircle2,
  warning: AlertTriangle,
  error: AlertCircle,
};

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const toastsRef = useRef<ToastItem[]>([]);
  const timersRef = useRef<Map<string, number>>(new Map());
  const nextIdRef = useRef(1);

  const clearTimer = useCallback((id: string) => {
    const timer = timersRef.current.get(id);
    if (timer !== undefined) {
      window.clearTimeout(timer);
      timersRef.current.delete(id);
    }
  }, []);

  const dismiss = useCallback(
    (id: string) => {
      clearTimer(id);
      const next = toastsRef.current.filter((item) => item.id !== id);
      toastsRef.current = next;
      setToasts(next);
    },
    [clearTimer],
  );

  const scheduleDismiss = useCallback(
    (id: string, durationMs: number) => {
      clearTimer(id);
      if (durationMs <= 0) {
        return;
      }
      const timer = window.setTimeout(() => {
        timersRef.current.delete(id);
        const next = toastsRef.current.filter((item) => item.id !== id);
        toastsRef.current = next;
        setToasts(next);
      }, durationMs);
      timersRef.current.set(id, timer);
    },
    [clearTimer],
  );

  const notify = useCallback(
    (input: ToastInput): string => {
      const normalizedMessage = input.message.trim();
      const durationMs =
        input.durationMs ??
        (input.tone === "error" ? DEFAULT_ERROR_DURATION_MS : DEFAULT_DURATION_MS);

      const current = toastsRef.current;
      const duplicate = current.find(
        (item) =>
          item.tone === input.tone &&
          item.title === input.title &&
          item.message === normalizedMessage,
      );
      if (duplicate) {
        scheduleDismiss(duplicate.id, durationMs);
        return duplicate.id;
      }

      const id = `cs-toast-${nextIdRef.current++}`;
      const appended: ToastItem[] = [
        ...current,
        { ...input, id, message: normalizedMessage, durationMs },
      ];
      let next = appended;
      if (appended.length > MAX_VISIBLE_TOASTS) {
        const evicted = appended.slice(0, appended.length - MAX_VISIBLE_TOASTS);
        for (const item of evicted) {
          clearTimer(item.id);
        }
        next = appended.slice(-MAX_VISIBLE_TOASTS);
      }

      toastsRef.current = next;
      setToasts(next);
      scheduleDismiss(id, durationMs);
      return id;
    },
    [clearTimer, scheduleDismiss],
  );

  const clearAll = useCallback(() => {
    for (const timer of timersRef.current.values()) {
      window.clearTimeout(timer);
    }
    timersRef.current.clear();
    toastsRef.current = [];
    setToasts([]);
  }, []);

  useEffect(() => {
    const timers = timersRef.current;
    return () => {
      for (const timer of timers.values()) {
        window.clearTimeout(timer);
      }
      timers.clear();
    };
  }, []);

  const value = useMemo<ToastContextValue>(
    () => ({ notify, dismiss, clearAll }),
    [notify, dismiss, clearAll],
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        className="cs-toast-region"
        role="region"
        aria-label="Notifications"
      >
        {toasts.map((toast) => {
          const Icon = TONE_ICON[toast.tone];
          const isAlert = toast.tone === "error";
          return (
            <div
              key={toast.id}
              className={`cs-toast cs-toast--${toast.tone}`}
              role={isAlert ? "alert" : "status"}
              aria-live={isAlert ? "assertive" : "polite"}
              onMouseEnter={() => clearTimer(toast.id)}
              onMouseLeave={() => scheduleDismiss(toast.id, toast.durationMs)}
              onFocus={() => clearTimer(toast.id)}
              onBlur={() => scheduleDismiss(toast.id, toast.durationMs)}
            >
              <Icon size={16} aria-hidden="true" className="cs-toast-icon" />
              <div className="cs-toast-body">
                {toast.title ? (
                  <span className="cs-toast-title">{toast.title}</span>
                ) : null}
                <span>{toast.message}</span>
              </div>
              <button
                type="button"
                className="cs-toast-close"
                aria-label="Dismiss notification"
                onClick={() => dismiss(toast.id)}
              >
                <X size={14} aria-hidden="true" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function useOptionalToast(): ToastContextValue | null {
  return useContext(ToastContext);
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error("useToast must be used within ToastProvider");
  }
  return ctx;
}
