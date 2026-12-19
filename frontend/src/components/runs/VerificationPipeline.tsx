import {
  AlertTriangle,
  CheckCircle2,
  Circle,
  Loader2,
  XCircle,
} from "lucide-react";
import "./VerificationPipeline.css";

export type PipelineStageStatus = "pending" | "active" | "completed" | "failed" | "warning";

export interface PipelineStage {
  id: string;
  step: number;
  title: string;
  detail: string;
  status: PipelineStageStatus;
}

export const PIPELINE_STAGE_DEFINITIONS: Array<{
  id: string;
  step: number;
  title: string;
  defaultDetail: string;
}> = [
  {
    id: "prepare",
    step: 1,
    title: "Clone & repository preparation",
    defaultDetail: "Checkout pinned commit SHA in isolated workspace",
  },
  {
    id: "static",
    step: 2,
    title: "Static analysis",
    defaultDetail: "Run lint & type checks (ruff, tsc)",
  },
  {
    id: "tests",
    step: 3,
    title: "Automated tests",
    defaultDetail: "Execute test suites (pytest, npm_test, go_test)",
  },
  {
    id: "impact",
    step: 4,
    title: "Impact analysis",
    defaultDetail: "Map affected files, imports & heuristic risk",
  },
  {
    id: "patches",
    step: 5,
    title: "Patch proposals",
    defaultDetail: "Prepare human-gated candidate patch previews",
  },
];

function StageIcon({ status }: { status: PipelineStageStatus }) {
  switch (status) {
    case "active":
      return <Loader2 size={15} aria-hidden="true" className="cs-spinner" color="var(--accent-primary)" />;
    case "completed":
      return <CheckCircle2 size={15} aria-hidden="true" color="var(--status-success-fg)" />;
    case "failed":
      return <XCircle size={15} aria-hidden="true" color="var(--status-error-fg)" />;
    case "warning":
      return <AlertTriangle size={15} aria-hidden="true" color="var(--status-warning-fg)" />;
    case "pending":
    default:
      return <Circle size={15} aria-hidden="true" color="var(--text-muted)" />;
  }
}

export interface VerificationPipelineProps {
  stages: PipelineStage[];
  title?: string;
  subtitle?: string;
  badgeText?: string;
}

export function VerificationPipeline({
  stages,
  title = "Verification Pipeline",
  subtitle,
  badgeText,
}: VerificationPipelineProps) {
  return (
    <section className="cs-card cs-stack" aria-label={title}>
      <div className="cs-row-between">
        <div>
          <h3 className="cs-card-title">{title}</h3>
          {subtitle ? <span className="cs-help">{subtitle}</span> : null}
        </div>
        {badgeText ? (
          <span className="cs-badge cs-badge--neutral">{badgeText}</span>
        ) : null}
      </div>

      <ol className="cs-pipeline">
        {stages.map((stage) => {
          const modifier =
            stage.status === "pending" ? "" : ` cs-pipeline-stage--${stage.status}`;
          return (
            <li
              key={stage.id}
              className={`cs-pipeline-stage${modifier}`}
              aria-current={stage.status === "active" ? "step" : undefined}
            >
              <div className="cs-pipeline-stage-top">
                <span className="cs-pipeline-step">STAGE {stage.step}</span>
                <StageIcon status={stage.status} />
              </div>
              <div className="cs-pipeline-title">{stage.title}</div>
              <div className="cs-pipeline-detail">{stage.detail}</div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
