import type { AuditTaskRow } from "../types";
import { normalizeTaskRow } from "../presentation";

type TaskDetailProps = {
  task: AuditTaskRow;
};

const panelStyle = {
  background: "linear-gradient(180deg, #ffffff 0%, #f8fafc 100%)",
  border: "1px solid #dbe4f0",
  borderRadius: "18px",
  boxShadow: "0 18px 45px rgba(15, 23, 42, 0.08)",
  padding: "20px 24px",
};

const statCardStyle = {
  background: "#eff6ff",
  borderRadius: "14px",
  padding: "14px 16px",
};

export default function TaskDetail({ task }: TaskDetailProps) {
  const normalizedTask = normalizeTaskRow(task);

  return (
    <section aria-label="任务详情" style={panelStyle}>
      <div
        style={{
          alignItems: "start",
          display: "flex",
          flexWrap: "wrap",
          gap: "16px",
          justifyContent: "space-between",
          marginBottom: "18px",
        }}
      >
        <div>
          <p
            style={{
              color: "#0f766e",
              fontSize: "0.82rem",
              fontWeight: 800,
              letterSpacing: "0.06em",
              margin: 0,
              textTransform: "uppercase",
            }}
          >
            任务详情
          </p>
          <h2
            style={{
              color: "#0f172a",
              fontSize: "1.2rem",
              margin: "8px 0 0",
            }}
          >
            {normalizedTask.taskName}
          </h2>
          <p
            style={{
              color: "#64748b",
              margin: "8px 0 0",
            }}
          >
            {typeof normalizedTask.taskId === "number"
              ? `任务编号：#${normalizedTask.taskId}`
              : "任务编号：--"}
          </p>
        </div>

        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: "10px",
          }}
        >
          <span style={pillStyle}>{normalizedTask.readinessState}</span>
          <span style={{ ...pillStyle, background: "#ecfeff", color: "#155e75" }}>
            {normalizedTask.executionState}
          </span>
        </div>
      </div>

      <div
        style={{
          display: "grid",
          gap: "12px",
          gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
        }}
      >
        <MetricCard label="QA 报告状态" value={normalizedTask.qaReportState ?? "未知"} />
        <MetricCard label="最近审查通道" value={normalizedTask.latestProvider ?? "--"} />
        <MetricCard label="最近模型" value={normalizedTask.latestModel ?? "--"} />
        <MetricCard
          label="最新评分"
          value={normalizedTask.latestScore == null ? "--" : String(normalizedTask.latestScore)}
        />
        <MetricCard label="最新结论" value={normalizedTask.latestVerdict || "--"} />
        <MetricCard label="任务根目录" value={normalizedTask.taskRootPath ?? "--"} isCode />
      </div>

      <div
        style={{
          display: "grid",
          gap: "12px",
          marginTop: "16px",
        }}
      >
        <MetricCard
          label="审查摘要"
          value={normalizedTask.latestSummary?.trim() || "暂无摘要"}
        />
        <MetricCard
          label="最近复核备注"
          value={normalizedTask.latestReviewRationale?.trim() || "暂无人工复核备注"}
        />
      </div>
    </section>
  );
}

function MetricCard({
  isCode = false,
  label,
  value,
}: {
  isCode?: boolean;
  label: string;
  value: string;
}) {
  return (
    <div style={statCardStyle}>
      <div
        style={{
          color: "#475569",
          fontSize: "0.82rem",
          marginBottom: "6px",
        }}
      >
        {label}
      </div>
      {isCode ? (
        <code
          style={{
            color: "#0f172a",
            display: "block",
            fontFamily: "SFMono-Regular, Menlo, Monaco, Consolas, monospace",
            fontSize: "0.92rem",
            lineHeight: 1.5,
            wordBreak: "break-all",
          }}
        >
          {value}
        </code>
      ) : (
        <div
          style={{
            color: "#0f172a",
            fontSize: "1.02rem",
            fontWeight: 700,
            lineHeight: 1.4,
          }}
        >
          {value}
        </div>
      )}
    </div>
  );
}

const pillStyle = {
  background: "#f0fdf4",
  borderRadius: "999px",
  color: "#166534",
  fontSize: "0.82rem",
  fontWeight: 700,
  padding: "8px 12px",
};
