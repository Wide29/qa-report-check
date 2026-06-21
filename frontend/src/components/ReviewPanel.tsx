import { useState } from "react";

type ReviewPanelProps = {
  onAccept: (rationale: string) => void;
  onReject: (rationale: string) => void;
  onRerun: (rationale: string) => void;
};

const panelStyle = {
  background: "linear-gradient(180deg, #ffffff 0%, #f8fafc 100%)",
  border: "1px solid #dbe4f0",
  borderRadius: "18px",
  boxShadow: "0 18px 45px rgba(15, 23, 42, 0.08)",
  padding: "20px 24px",
};

export default function ReviewPanel({
  onAccept,
  onReject,
  onRerun,
}: ReviewPanelProps) {
  const [rationale, setRationale] = useState("");

  return (
    <section aria-label="审查面板" style={panelStyle}>
      <div style={{ marginBottom: "16px" }}>
        <h2
          style={{
            color: "#0f172a",
            fontSize: "1.1rem",
            margin: 0,
          }}
        >
          审查动作
        </h2>
        <p
          style={{
            color: "#475569",
            lineHeight: 1.6,
            margin: "6px 0 0",
          }}
        >
          先记录备注，再决定接受、退回，或请求重新执行本题审查。
        </p>
      </div>

      <label
        htmlFor="review-rationale"
        style={{
          color: "#1e293b",
          display: "grid",
          fontWeight: 600,
          gap: "8px",
          marginBottom: "16px",
        }}
      >
        备注
        <textarea
          id="review-rationale"
          onChange={(event) => setRationale(event.target.value)}
          placeholder="补充本次人工审查结论或重跑原因"
          rows={5}
          style={{
            background: "#ffffff",
            border: "1px solid #cbd5e1",
            borderRadius: "14px",
            color: "#0f172a",
            font: "inherit",
            padding: "12px 14px",
            resize: "vertical",
          }}
          value={rationale}
        />
      </label>

      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "12px",
        }}
      >
        <button
          onClick={() => onAccept(rationale)}
          style={{ ...actionButtonStyle, background: "#0f766e" }}
          type="button"
        >
          接受这次审查
        </button>
        <button
          onClick={() => onReject(rationale)}
          style={{ ...actionButtonStyle, background: "#b45309" }}
          type="button"
        >
          标记退回
        </button>
        <button
          onClick={() => onRerun(rationale)}
          style={{ ...actionButtonStyle, background: "#2563eb" }}
          type="button"
        >
          重跑该题
        </button>
      </div>
    </section>
  );
}

const actionButtonStyle = {
  border: 0,
  borderRadius: "999px",
  color: "#ffffff",
  cursor: "pointer",
  fontSize: "0.95rem",
  fontWeight: 700,
  padding: "12px 18px",
};
