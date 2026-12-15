interface LogsViewerProps {
  logsExcerpt: string | null;
  logsTruncated: boolean;
}

export function LogsViewer({ logsExcerpt, logsTruncated }: LogsViewerProps) {
  return (
    <div className="card stack">
      <div className="row-between">
        <h3 style={{ margin: 0 }}>Execution Logs</h3>
        {logsTruncated ? (
          <span className="badge badge-warning">logs truncated at size limit</span>
        ) : null}
      </div>
      {logsExcerpt ? (
        <pre className="code-block">{logsExcerpt}</pre>
      ) : (
        <span className="help-text">No log output captured.</span>
      )}
    </div>
  );
}
