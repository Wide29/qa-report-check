import type { AuditTaskRow } from "../types";
import { formatTaskIdentity, normalizeTaskRow } from "../presentation";

type TaskTableProps = {
  rows: AuditTaskRow[];
};

const panelStyle = {
  background: "#ffffff",
  border: "1px solid #dbe4f0",
  borderRadius: "18px",
  boxShadow: "0 18px 45px rgba(15, 23, 42, 0.08)",
  overflow: "hidden",
};

export default function TaskTable({ rows }: TaskTableProps) {
  return (
    <section aria-label="任务审查表" style={panelStyle}>
      <div
        style={{
          alignItems: "center",
          borderBottom: "1px solid #e2e8f0",
          display: "flex",
          justifyContent: "space-between",
          padding: "18px 20px",
        }}
      >
        <div>
          <h2
            style={{
              color: "#0f172a",
              fontSize: "1.1rem",
              margin: 0,
            }}
          >
            审查任务列表
          </h2>
          <p style={{ color: "#64748b", margin: "6px 0 0" }}>
            聚合就绪状态、执行状态和最近结论，方便本地联调。
          </p>
        </div>
        <span
          style={{
            background: "#ecfeff",
            borderRadius: "999px",
            color: "#155e75",
            fontSize: "0.82rem",
            fontWeight: 700,
            padding: "8px 12px",
          }}
        >
          {rows.length} 个任务
        </span>
      </div>

      <table
        style={{
          borderCollapse: "collapse",
          width: "100%",
        }}
      >
        <thead style={{ background: "#f8fafc" }}>
          <tr>
            <th scope="col" style={headerCellStyle}>
              任务名称
            </th>
            <th scope="col" style={headerCellStyle}>
              就绪状态
            </th>
            <th scope="col" style={headerCellStyle}>
              执行状态
            </th>
            <th scope="col" style={headerCellStyle}>
              最新结论
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const normalizedRow = normalizeTaskRow(row);

            return (
              <tr key={normalizedRow.taskId ?? normalizedRow.taskName}>
                <td style={bodyCellStyle}>
                  {formatTaskIdentity(normalizedRow)}
                </td>
                <td style={bodyCellStyle}>{normalizedRow.readinessState}</td>
                <td style={bodyCellStyle}>{normalizedRow.executionState}</td>
                <td style={bodyCellStyle}>{normalizedRow.latestVerdict}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

const headerCellStyle = {
  color: "#475569",
  fontSize: "0.82rem",
  fontWeight: 700,
  letterSpacing: "0.02em",
  padding: "14px 20px",
  textAlign: "left" as const,
  textTransform: "uppercase" as const,
};

const bodyCellStyle = {
  borderTop: "1px solid #e2e8f0",
  color: "#0f172a",
  padding: "16px 20px",
  verticalAlign: "top" as const,
};
