export function LoadingSkeleton({ lines = 3 }: { lines?: number }) {
  return (
    <div className="card stack" aria-busy="true" aria-label="Loading">
      {Array.from({ length: lines }).map((_, index) => (
        <div
          key={index}
          className="skeleton"
          style={{ width: index === 0 ? "45%" : index === lines - 1 ? "70%" : "95%" }}
        />
      ))}
    </div>
  );
}
