import { localizeLogOutput } from "../presentation";

type LogViewerProps = {
  logs?: string | string[] | null;
};

const panelStyle = {
  background: "#0f172a",
  border: "1px solid #1e293b",
  borderRadius: "18px",
  boxShadow: "0 18px 45px rgba(15, 23, 42, 0.16)",
  overflow: "hidden",
};

export default function LogViewer({ logs }: LogViewerProps) {
  const localizedLogs = localizeLogOutput(logs);
  const content = Array.isArray(localizedLogs)
    ? localizedLogs.join("\n")
    : localizedLogs?.trim() || "暂无日志";

  return (
    <section aria-label="日志面板" style={panelStyle}>
      <div
        style={{
          borderBottom: "1px solid rgba(148, 163, 184, 0.2)",
          padding: "16px 20px",
        }}
      >
        <h2
          style={{
            color: "#e2e8f0",
            fontSize: "1.05rem",
            margin: 0,
          }}
        >
          运行日志
        </h2>
        <p
          style={{
            color: "#94a3b8",
            margin: "6px 0 0",
          }}
        >
          只读展示当前任务最近一次执行输出。
        </p>
      </div>
      <pre
        style={{
          color: "#bfdbfe",
          fontFamily: "SFMono-Regular, Menlo, Monaco, Consolas, monospace",
          fontSize: "0.9rem",
          lineHeight: 1.6,
          margin: 0,
          maxHeight: "280px",
          minHeight: "180px",
          overflow: "auto",
          padding: "18px 20px",
          whiteSpace: "pre-wrap",
          wordBreak: "break-word",
        }}
      >
        {content}
      </pre>
    </section>
  );
}
