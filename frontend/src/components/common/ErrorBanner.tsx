import { Link } from "react-router-dom";
import { CodeSentinelApiError } from "../../api/client";

interface ErrorBannerProps {
  error: unknown;
  onRetry?: () => void;
}

export function ErrorBanner({ error, onRetry }: ErrorBannerProps) {
  if (!error) return null;

  const apiErr = error instanceof CodeSentinelApiError ? error : null;
  const message =
    apiErr?.message ??
    (error instanceof Error ? error.message : "An unexpected error occurred.");

  const statusNote =
    apiErr?.status === 401
      ? "Authentication is required or your session expired."
      : apiErr?.status === 403
        ? "Access denied by run or workspace ownership rules."
        : apiErr?.status === 429
          ? `Rate limit reached.${
              apiErr.retryAfterSeconds
                ? ` Retry after ${apiErr.retryAfterSeconds}s.`
                : ""
            }`
          : apiErr?.status === 0
            ? "Network error while contacting the backend API."
            : null;

  return (
    <div className="alert alert-error stack" role="alert">
      <div className="row-between">
        <div>
          <strong>{apiErr ? apiErr.code : "ERROR"}</strong>: {message}
        </div>
        <div className="row">
          {apiErr?.status === 401 ? (
            <Link to="/signin" className="btn btn-sm btn-primary">
              Sign In
            </Link>
          ) : null}
          {onRetry ? (
            <button type="button" className="btn btn-sm" onClick={onRetry}>
              Retry
            </button>
          ) : null}
        </div>
      </div>
      {statusNote ? <div className="help-text">{statusNote}</div> : null}
      {apiErr && apiErr.details.length > 0 ? (
        <ul style={{ margin: 0, paddingLeft: "1.25rem", fontSize: "0.85rem" }}>
          {apiErr.details.map((d, idx) => (
            <li key={`${d.field ?? "field"}-${idx}`}>
              {d.field ? <span className="mono">{d.field}: </span> : null}
              {d.issue ?? "Invalid value"}
            </li>
          ))}
        </ul>
      ) : null}
      {apiErr?.requestId ? (
        <div className="help-text mono">Request ID: {apiErr.requestId}</div>
      ) : null}
    </div>
  );
}
