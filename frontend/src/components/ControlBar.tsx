import type { AuditProvider, ProviderConfig, QueueConfig } from "../types";

type ControlBarProps = {
  concurrency: number;
  isLoading: boolean;
  onConcurrencyChange: (value: number) => void;
  onProviderChange: (value: AuditProvider) => void;
  onStartReview?: () => void;
  providerConfig?: ProviderConfig | null;
  queueConfig?: QueueConfig | null;
  selectedProvider: AuditProvider;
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
  padding: "12px 14px",
  minWidth: "110px",
};

export default function ControlBar({
  concurrency,
  isLoading,
  onConcurrencyChange,
  onProviderChange,
  onStartReview,
  providerConfig,
  queueConfig,
  selectedProvider,
}: ControlBarProps) {
  const providerEntries = providerConfig ? Object.entries(providerConfig.providers) : [];

  return (
    <section aria-label="审查控制条" style={panelStyle}>
      <div
        style={{
          alignItems: "center",
          display: "flex",
          flexWrap: "wrap",
          gap: "16px",
          justifyContent: "space-between",
        }}
      >
        <div>
          <p
            style={{
              color: "#0f172a",
              fontSize: "1.05rem",
              fontWeight: 700,
              margin: 0,
            }}
          >
            审查批次控制
          </p>
          <p
            style={{
              color: "#475569",
              margin: "6px 0 0",
            }}
          >
            先配置并发，再手动触发一次本地审查流程。
          </p>
          <p
            style={{
              color: "#0f766e",
              fontSize: "0.92rem",
              fontWeight: 700,
              margin: "8px 0 0",
            }}
          >
            当前审查通道：{selectedProvider}
          </p>
        </div>
        <button
          onClick={onStartReview}
          style={{
            background: isLoading ? "#94a3b8" : "#0f766e",
            border: 0,
            borderRadius: "999px",
            color: "#ffffff",
            cursor: isLoading ? "not-allowed" : "pointer",
            fontSize: "0.95rem",
            fontWeight: 700,
            padding: "12px 22px",
          }}
          type="button"
        >
          开始审查
        </button>
      </div>

      <div
        style={{
          alignItems: "end",
          display: "flex",
          flexWrap: "wrap",
          gap: "18px",
          marginTop: "18px",
        }}
      >
        <label
          htmlFor="concurrency"
          style={{
            color: "#1e293b",
            display: "grid",
            fontWeight: 600,
            gap: "8px",
          }}
        >
          并发数
          <input
            id="concurrency"
            min={1}
            onChange={(event) => {
              const nextValue = Number(event.target.value);
              onConcurrencyChange(Number.isFinite(nextValue) ? nextValue : 1);
            }}
            style={{
              background: "#ffffff",
              border: "1px solid #cbd5e1",
              borderRadius: "12px",
              color: "#0f172a",
              fontSize: "1rem",
              padding: "10px 12px",
              width: "120px",
            }}
            type="number"
            value={concurrency}
          />
        </label>

        <label
          htmlFor="provider"
          style={{
            color: "#1e293b",
            display: "grid",
            fontWeight: 600,
            gap: "8px",
          }}
        >
          审查通道
          <select
            id="provider"
            onChange={(event) => onProviderChange(event.target.value as AuditProvider)}
            style={{
              background: "#ffffff",
              border: "1px solid #cbd5e1",
              borderRadius: "12px",
              color: "#0f172a",
              fontSize: "1rem",
              padding: "10px 12px",
              width: "180px",
            }}
            value={selectedProvider}
          >
            {providerEntries.length > 0
              ? providerEntries.map(([providerName]) => (
                  <option key={providerName} value={providerName}>
                    {providerName}
                  </option>
                ))
              : (
                  <option value={selectedProvider}>{selectedProvider}</option>
                )}
          </select>
        </label>

        <div style={{ display: "flex", flexWrap: "wrap", gap: "12px" }}>
          <div style={statCardStyle}>
            <div style={{ color: "#475569", fontSize: "0.82rem" }}>队列上限</div>
            <div style={{ color: "#0f172a", fontSize: "1.1rem", fontWeight: 700 }}>
              {queueConfig?.max_workers ?? concurrency}
            </div>
          </div>
          <div style={statCardStyle}>
            <div style={{ color: "#475569", fontSize: "0.82rem" }}>排队中</div>
            <div style={{ color: "#0f172a", fontSize: "1.1rem", fontWeight: 700 }}>
              {queueConfig?.pending_count ?? 0}
            </div>
          </div>
          <div style={statCardStyle}>
            <div style={{ color: "#475569", fontSize: "0.82rem" }}>进行中</div>
            <div style={{ color: "#0f172a", fontSize: "1.1rem", fontWeight: 700 }}>
              {queueConfig?.active_count ?? 0}
            </div>
          </div>
        </div>
      </div>

      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "10px",
          marginTop: "18px",
        }}
      >
        {providerEntries.map(([providerName, providerState]) => (
          <div
            key={providerName}
            style={{
              background: providerState.configured ? "#ecfeff" : "#fff7ed",
              border: `1px solid ${providerState.configured ? "#99f6e4" : "#fdba74"}`,
              borderRadius: "999px",
              color: "#0f172a",
              fontSize: "0.86rem",
              padding: "8px 12px",
            }}
          >
            {providerName}：{providerState.configured ? "已就绪" : `缺少 ${providerState.missing.join(", ")}`}
          </div>
        ))}
      </div>
    </section>
  );
}
