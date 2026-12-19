import { useState } from "react";
import { Activity, AlertTriangle, CheckCircle2, Clock, Layers } from "lucide-react";
import type { RunStatusResponse } from "../../types/contracts.ts";
import { formatDurationMs } from "../../utils/formatters.ts";
import "./DashboardAnalytics.css";

interface KpiItem {
  label: string;
  value: string;
  subtitle: string;
  tone?: "default" | "passed" | "warning" | "unavailable";
  icon: typeof Layers;
}

export interface DashboardKpiGridProps {
  isDemoMode: boolean;
  runs: RunStatusResponse[];
  totalRuns: number;
}

function computeRealPassRate(runs: RunStatusResponse[]): { value: string; subtitle: string; tone: KpiItem["tone"] } {
  const evaluated = runs.filter(
    (r) => r.test_outcome === "passed" || r.test_outcome === "failed" || r.test_outcome === "error",
  );
  if (evaluated.length === 0) {
    return {
      value: "Unavailable",
      subtitle: "No evaluated test outcomes on this page",
      tone: "unavailable",
    };
  }
  const passed = evaluated.filter((r) => r.test_outcome === "passed").length;
  const pct = Math.round((passed / evaluated.length) * 100);
  return {
    value: `${pct}%`,
    subtitle: `${passed} of ${evaluated.length} evaluated runs (page)`,
    tone: pct >= 80 ? "passed" : "warning",
  };
}

function computeAverageVerificationTime(runs: RunStatusResponse[]): {
  value: string;
  subtitle: string;
  tone: KpiItem["tone"];
} {
  const durations: number[] = [];
  for (const run of runs) {
    if (!run.started_at || !run.completed_at) {
      continue;
    }
    const startMs = Date.parse(run.started_at);
    const endMs = Date.parse(run.completed_at);
    if (Number.isFinite(startMs) && Number.isFinite(endMs) && endMs >= startMs) {
      durations.push(endMs - startMs);
    }
  }
  if (durations.length === 0) {
    return {
      value: "Unavailable",
      subtitle: "No completed run timings on this page",
      tone: "unavailable",
    };
  }
  const avgMs = durations.reduce((sum, val) => sum + val, 0) / durations.length;
  return {
    value: formatDurationMs(avgMs),
    subtitle: `Across ${durations.length} completed ${durations.length === 1 ? "run" : "runs"} (page)`,
    tone: "default",
  };
}

export function DashboardKpiGrid({ isDemoMode, runs, totalRuns }: DashboardKpiGridProps) {
  const items: KpiItem[] = isDemoMode
    ? [
        {
          label: "Total Runs",
          value: "128",
          subtitle: "Sample workspace metric (Demo Mode)",
          icon: Layers,
        },
        {
          label: "Pass Rate",
          value: "87%",
          subtitle: "Sample workspace metric (Demo Mode)",
          tone: "passed",
          icon: CheckCircle2,
        },
        {
          label: "High-Risk Findings",
          value: "6",
          subtitle: "Sample workspace metric (Demo Mode)",
          tone: "warning",
          icon: AlertTriangle,
        },
        {
          label: "Average Verification Time",
          value: "1m 42s",
          subtitle: "Sample workspace metric (Demo Mode)",
          icon: Clock,
        },
      ]
    : (() => {
        const passRate = computeRealPassRate(runs);
        const avgTime = computeAverageVerificationTime(runs);
        return [
          {
            label: "Total Runs",
            value: String(totalRuns),
            subtitle: "Matching backend or session runs",
            icon: Layers,
          },
          {
            label: "Pass Rate",
            value: passRate.value,
            subtitle: passRate.subtitle,
            tone: passRate.tone,
            icon: CheckCircle2,
          },
          {
            label: "High-Risk Findings",
            value: "Unavailable",
            subtitle: "Inspect individual runs for finding severity",
            tone: "unavailable",
            icon: AlertTriangle,
          },
          {
            label: "Average Verification Time",
            value: avgTime.value,
            subtitle: avgTime.subtitle,
            tone: avgTime.tone,
            icon: Clock,
          },
        ];
      })();

  return (
    <section aria-label="Verification KPIs" className="cs-kpi-grid">
      {items.map((item) => {
        const Icon = item.icon;
        const valueClass =
          item.tone === "unavailable"
            ? "cs-kpi-value cs-kpi-value--unavailable"
            : item.tone === "passed"
              ? "cs-kpi-value cs-kpi-value--passed"
              : item.tone === "warning"
                ? "cs-kpi-value cs-kpi-value--warning"
                : "cs-kpi-value";
        return (
          <div key={item.label} className="cs-kpi-card">
            <div className="cs-kpi-header">
              <span className="cs-kpi-label">{item.label}</span>
              <Icon size={15} aria-hidden="true" color="var(--text-muted)" />
            </div>
            <div className={valueClass}>{item.value}</div>
            <div className="cs-kpi-sub">{item.subtitle}</div>
          </div>
        );
      })}
    </section>
  );
}

interface OutcomeSlice {
  key: "passed" | "failed" | "unverified";
  label: string;
  count: number;
  color: string;
}

export interface OutcomeDonutChartProps {
  runs: RunStatusResponse[];
  isDemoMode: boolean;
}

export function OutcomeDonutChart({ runs, isDemoMode }: OutcomeDonutChartProps) {
  const [activeKey, setActiveKey] = useState<OutcomeSlice["key"] | null>(null);

  const passedCount = runs.filter((r) => r.test_outcome === "passed").length;
  const failedCount = runs.filter(
    (r) => r.test_outcome === "failed" || r.test_outcome === "error",
  ).length;
  const unverifiedCount = runs.filter(
    (r) => r.test_outcome === "unverified" || r.test_outcome === "not_run",
  ).length;

  const slices: OutcomeSlice[] = [
    { key: "passed", label: "Passed", count: passedCount, color: "var(--accent-success)" },
    { key: "failed", label: "Failed", count: failedCount, color: "var(--accent-error)" },
    { key: "unverified", label: "Unverified", count: unverifiedCount, color: "var(--accent-warning)" },
  ];

  const total = passedCount + failedCount + unverifiedCount;
  const radius = 52;
  const circumference = 2 * Math.PI * radius;

  let cumulativeFraction = 0;
  const segments = slices.map((slice) => {
    const fraction = total > 0 ? slice.count / total : 0;
    const dashLength = fraction * circumference;
    const dashOffset = -cumulativeFraction * circumference;
    cumulativeFraction += fraction;
    return { ...slice, fraction, dashLength, dashOffset };
  });

  const activeSlice = segments.find((s) => s.key === activeKey) ?? null;

  return (
    <section className="cs-card cs-stack" aria-label="Verification outcome distribution">
      <div className="cs-row-between">
        <div>
          <h3 className="cs-card-title">Verification Outcomes</h3>
          <span className="cs-help">
            {isDemoMode
              ? "Sample run outcomes (Passed, Failed, Unverified)"
              : "Current page run outcomes (Passed, Failed, Unverified)"}
          </span>
        </div>
        {isDemoMode && <span className="badge badge-warning cs-demo-badge">SAMPLE DATA</span>}
      </div>

      {total === 0 ? (
        <p className="cs-help" style={{ margin: 0 }}>
          No runs loaded to plot verification outcomes.
        </p>
      ) : (
        <>
          <div className="cs-donut-layout">
            <svg
              className="cs-donut-svg"
              viewBox="0 0 140 140"
              role="img"
              aria-label={`Verification outcomes: ${passedCount} Passed, ${failedCount} Failed, ${unverifiedCount} Unverified`}
            >
              <circle
                cx="70"
                cy="70"
                r={radius}
                fill="none"
                stroke="var(--border-subtle)"
                strokeWidth="18"
              />
              {segments.map((seg) =>
                seg.count > 0 ? (
                  <circle
                    key={seg.key}
                    cx="70"
                    cy="70"
                    r={radius}
                    fill="none"
                    stroke={seg.color}
                    strokeWidth={activeKey === seg.key ? "21" : "18"}
                    strokeDasharray={`${seg.dashLength} ${circumference}`}
                    strokeDashoffset={seg.dashOffset}
                    transform="rotate(-90 70 70)"
                    className="cs-donut-segment"
                    onMouseEnter={() => setActiveKey(seg.key)}
                    onMouseLeave={() => setActiveKey(null)}
                    onClick={() => setActiveKey((prev) => (prev === seg.key ? null : seg.key))}
                  >
                    <title>{`${seg.label}: ${seg.count} (${Math.round(seg.fraction * 100)}%)`}</title>
                  </circle>
                ) : null,
              )}
              <text x="70" y="68" textAnchor="middle" className="cs-donut-center-value">
                {total}
              </text>
              <text x="70" y="84" textAnchor="middle" className="cs-donut-center-label">
                {total === 1 ? "run" : "runs"}
              </text>
            </svg>

            <ul className="cs-donut-legend">
              {segments.map((seg) => {
                const pct = total > 0 ? Math.round(seg.fraction * 100) : 0;
                return (
                  <li key={seg.key}>
                    <button
                      type="button"
                      className={`cs-donut-legend-btn${
                        activeKey === seg.key ? " cs-donut-legend-btn--active" : ""
                      }`}
                      onMouseEnter={() => setActiveKey(seg.key)}
                      onMouseLeave={() => setActiveKey(null)}
                      onFocus={() => setActiveKey(seg.key)}
                      onBlur={() => setActiveKey(null)}
                      onClick={() => setActiveKey((prev) => (prev === seg.key ? null : seg.key))}
                    >
                      <span className="cs-donut-legend-left">
                        <span
                          className="cs-donut-swatch"
                          style={{ backgroundColor: seg.color }}
                          aria-hidden="true"
                        />
                        <span>{seg.label}</span>
                      </span>
                      <span className="cs-mono">
                        {seg.count} ({pct}%)
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>

          <div className="cs-chart-tooltip" aria-live="polite">
            {activeSlice
              ? `${activeSlice.label}: ${activeSlice.count} of ${total} runs (${Math.round(activeSlice.fraction * 100)}%)`
              : "Hover or focus an outcome to inspect exact run counts."}
          </div>
        </>
      )}
    </section>
  );
}

interface ActivityBucket {
  label: string;
  rangeLabel: string;
  count: number;
}

export interface Activity24hChartProps {
  runs: RunStatusResponse[];
  isDemoMode: boolean;
}

function build24hBuckets(runs: RunStatusResponse[], anchorMs: number): ActivityBucket[] {
  const bucketMs = 4 * 60 * 60 * 1000;
  const startMs = anchorMs - 24 * 60 * 60 * 1000;
  const buckets: ActivityBucket[] = [];

  for (let i = 0; i < 6; i += 1) {
    const bStart = new Date(startMs + i * bucketMs);
    const bEnd = new Date(startMs + (i + 1) * bucketMs);
    const pad = (n: number) => String(n).padStart(2, "0");
    buckets.push({
      label: `${pad(bStart.getUTCHours())}:00`,
      rangeLabel: `${pad(bStart.getUTCHours())}:00–${pad(bEnd.getUTCHours())}:00 UTC`,
      count: 0,
    });
  }

  for (const run of runs) {
    const ts = Date.parse(run.created_at);
    if (!Number.isFinite(ts) || ts < startMs || ts > anchorMs) {
      continue;
    }
    const idx = Math.min(5, Math.max(0, Math.floor((ts - startMs) / bucketMs)));
    buckets[idx].count += 1;
  }

  return buckets;
}

export function Activity24hChart({ runs, isDemoMode }: Activity24hChartProps) {
  const [activeIdx, setActiveIdx] = useState<number | null>(null);

  const anchorMs = isDemoMode ? Date.parse("2026-12-18T12:00:00Z") : Date.now();
  const buckets = build24hBuckets(runs, anchorMs);
  const totalIn24h = buckets.reduce((sum, b) => sum + b.count, 0);
  const maxCount = Math.max(1, ...buckets.map((b) => b.count));

  const activeBucket = activeIdx !== null ? buckets[activeIdx] : null;

  return (
    <section className="cs-card cs-stack" aria-label="24-hour verification activity">
      <div className="cs-row-between">
        <div>
          <h3 className="cs-card-title">
            <Activity size={16} aria-hidden="true" />
            <span>24-Hour Verification Activity</span>
          </h3>
          <span className="cs-help">
            {isDemoMode
              ? "Sample 24h distribution across 4-hour UTC windows"
              : "Runs created in the last 24 hours (4-hour UTC buckets)"}
          </span>
        </div>
        {isDemoMode && <span className="badge badge-warning cs-demo-badge">SAMPLE DATA</span>}
      </div>

      {totalIn24h === 0 ? (
        <p className="cs-help" style={{ margin: 0 }}>
          No verification runs recorded in the last 24 hours.
        </p>
      ) : (
        <>
          <div className="cs-activity-bars" role="group" aria-label="24-hour activity bars">
            {buckets.map((bucket, idx) => {
              const heightPct = bucket.count > 0 ? Math.max(14, Math.round((bucket.count / maxCount) * 100)) : 4;
              return (
                <button
                  key={bucket.label}
                  type="button"
                  className={`cs-activity-col${activeIdx === idx ? " cs-activity-col--active" : ""}`}
                  aria-label={`${bucket.rangeLabel}: ${bucket.count} ${bucket.count === 1 ? "run" : "runs"}`}
                  onMouseEnter={() => setActiveIdx(idx)}
                  onMouseLeave={() => setActiveIdx(null)}
                  onFocus={() => setActiveIdx(idx)}
                  onBlur={() => setActiveIdx(null)}
                >
                  <div className="cs-activity-bar-wrap">
                    <div
                      className={`cs-activity-bar${bucket.count === 0 ? " cs-activity-bar--empty" : ""}`}
                      style={{ height: `${heightPct}%` }}
                    />
                  </div>
                  <span className="cs-activity-label">{bucket.label}</span>
                </button>
              );
            })}
          </div>

          <div className="cs-chart-tooltip" aria-live="polite">
            {activeBucket
              ? `${activeBucket.rangeLabel}: ${activeBucket.count} ${activeBucket.count === 1 ? "run" : "runs"}`
              : `${totalIn24h} ${totalIn24h === 1 ? "run" : "runs"} in this 24-hour window. Hover or focus a bar for details.`}
          </div>
        </>
      )}
    </section>
  );
}
