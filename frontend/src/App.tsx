import { useEffect, useState } from "react";
import {
  fetchAuditTasks,
  fetchProviderConfig,
  fetchQueueConfig,
  startAuditBatch,
  submitReviewDecision,
} from "./api";
import ControlBar from "./components/ControlBar";
import ImportPanel from "./components/ImportPanel";
import LogViewer from "./components/LogViewer";
import ReviewPanel from "./components/ReviewPanel";
import TaskDetail from "./components/TaskDetail";
import TaskTable from "./components/TaskTable";
import {
  formatTaskIdentity,
  localizeExecutionState,
  localizeVerdict,
  normalizeTaskRows,
} from "./presentation";
import type {
  AuditProvider,
  ImportedTaskRecord,
  AuditTaskRow,
  ProviderConfig,
  QueueConfig,
  ReviewDecision,
} from "./types";

const defaultRows: AuditTaskRow[] = normalizeTaskRows([
  {
    taskId: 1,
    taskName: "a1-dd-financial-reconciliation",
    readinessState: "ready",
    executionState: "idle",
    latestVerdict: "人工确认通过",
    latestScore: 8.7,
    qaReportState: "已提供",
    taskRootPath: "/tmp/batch-qa-audit/a1-dd-financial-reconciliation",
    latestRunId: 101,
    latestLog: [
      "[audit] opened qa_report.md",
      "[audit] summary score: 8.7",
      "[audit] verdict: 人工确认通过",
    ],
    latestReviewRationale: "抽检结果稳定，可继续进入导出。",
  },
  {
    taskId: 2,
    taskName: "a1-dd-variance-followup",
    readinessState: "待预加载",
    executionState: "queued",
    latestVerdict: "pending",
    latestScore: null,
    qaReportState: "缺失",
    taskRootPath: "/tmp/batch-qa-audit/a1-dd-variance-followup",
    latestRunId: 102,
    latestLog: "[audit] waiting for preload assets before rerun",
  },
]);

const fallbackQueueConfig: QueueConfig = {
  max_workers: 1,
  pending_count: 1,
  active_count: 0,
  submitted_count: defaultRows.length,
};

const fallbackProviderConfig: ProviderConfig = {
  currentProvider: "cli",
  providers: {
    cli: { configured: true, missing: [] },
    openai: { configured: false, missing: ["OPENAI_API_KEY"] },
    claude: { configured: false, missing: ["ANTHROPIC_API_KEY"] },
    deepseek: { configured: false, missing: ["DEEPSEEK_API_KEY"] },
  },
};

export default function App() {
  const [rows, setRows] = useState(defaultRows);
  const [selectedTaskId, setSelectedTaskId] = useState<number | null>(
    defaultRows[0]?.taskId ?? null,
  );
  const [concurrency, setConcurrency] = useState(fallbackQueueConfig.max_workers);
  const [queueConfig, setQueueConfig] = useState<QueueConfig>(fallbackQueueConfig);
  const [providerConfig, setProviderConfig] = useState<ProviderConfig>(fallbackProviderConfig);
  const [selectedProvider, setSelectedProvider] = useState<AuditProvider>(
    fallbackProviderConfig.currentProvider,
  );
  const [statusMessage, setStatusMessage] = useState("当前使用本地样例数据串联批量审查工作台闭环。");

  async function refreshAuditTasks(
    preferredTaskId?: number | null,
    preserveCurrentSelectionOnMissingPreferred = true,
  ) {
    const taskPayload = await fetchAuditTasks();
    const normalizedRows = normalizeTaskRows(taskPayload.items);

    if (normalizedRows.length === 0) {
      setRows([]);
      return;
    }

    setRows(normalizedRows);
    setSelectedTaskId((current) =>
      normalizedRows.some((row) => row.taskId === preferredTaskId)
        ? preferredTaskId ?? null
        : preserveCurrentSelectionOnMissingPreferred &&
            normalizedRows.some((row) => row.taskId === current)
          ? current
          : selectPreferredTask(normalizedRows)?.taskId ?? current,
    );
  }

  async function handleImported(items: ImportedTaskRecord[]) {
    const latestImportedTaskId = items.at(-1)?.auditTask.id;

    try {
      await refreshAuditTasks(latestImportedTaskId, false);
    } catch {
      // 刷新失败也不影响导入成功，保留现有任务列表
    }
    setStatusMessage(`已完成 ${items.length} 个题包导入，可继续发起批量审查。`);
  }

  useEffect(() => {
    if (typeof fetch !== "function") {
      return;
    }

    let isMounted = true;

    void fetchQueueConfig()
      .then((config) => {
        if (!isMounted) {
          return;
        }

        setQueueConfig(config);
        setConcurrency(config.max_workers);
      })
      .catch(() => {
        // Keep the workbench usable against local defaults when the backend is absent.
      });

    void fetchProviderConfig()
      .then((config) => {
        if (!isMounted) {
          return;
        }

        setProviderConfig(config);
        setSelectedProvider(config.currentProvider);
      })
      .catch(() => {
        // Keep the workbench usable against local defaults when the backend is absent.
      });

    void refreshAuditTasks().catch(() => {
      // Keep the workbench usable against local defaults when the backend is absent.
    });

    return () => {
      isMounted = false;
    };
  }, []);

  const selectedTask = rows.find((row) => row.taskId === selectedTaskId) ?? rows[0] ?? null;

  async function handleReview(decision: ReviewDecision, rationale: string) {
    if (!selectedTask) {
      return;
    }

    const note = rationale.trim();

    setRows((currentRows) =>
      currentRows.map((row) =>
        row.taskId === selectedTask.taskId
          ? {
              ...row,
              executionState: "已完成",
              latestVerdict: decision,
              latestReviewRationale: note || row.latestReviewRationale || null,
              latestLog: [
                ...(Array.isArray(row.latestLog)
                  ? row.latestLog
                  : row.latestLog
                    ? [row.latestLog]
                    : []),
                `[复核] ${decision}${note ? `：${note}` : ""}`,
              ],
            }
          : row,
      ),
    );
    setStatusMessage(`${selectedTask.taskName} 已更新为 ${decision}。`);

    if (!selectedTask.latestRunId || typeof fetch !== "function") {
      return;
    }

    try {
      await submitReviewDecision(selectedTask.latestRunId, decision, note);
      await refreshAuditTasks();
      setStatusMessage(`${selectedTask.taskName} 已同步提交 ${decision}。`);
    } catch {
      setStatusMessage(`${selectedTask.taskName} 已本地更新为 ${decision}，后端提交稍后再试。`);
    }
  }

  async function handleStartReview() {
    const taskIds = rows
      .map((row) => row.taskId)
      .filter((taskId): taskId is number => typeof taskId === "number");

    if (taskIds.length === 0 || typeof fetch !== "function") {
      setStatusMessage(`已在本地发起审查演示，当前审查通道为 ${selectedProvider}。`);
      return;
    }

    setStatusMessage(`正在使用 ${selectedProvider} 发起 ${taskIds.length} 个任务的审查。`);

    try {
      const result = await startAuditBatch(taskIds, selectedProvider);
      const resultByTaskId = new Map(result.items.map((item) => [item.taskId, item]));

      setRows((currentRows) =>
        currentRows.map((row) => {
          const startItem =
            typeof row.taskId === "number" ? resultByTaskId.get(row.taskId) : undefined;

          if (!startItem) {
            return row;
          }

          return {
            ...row,
            executionState: localizeExecutionState(startItem.executionState),
            latestRunId: startItem.runId ?? row.latestRunId ?? null,
            latestVerdict:
              startItem.status === "completed"
                ? "待人工复核"
                : startItem.status === "task_not_found"
                  ? "任务不存在"
                  : localizeVerdict(startItem.status),
          };
        }),
      );

      const completedCount = result.items.filter((item) => item.status === "completed").length;
      await refreshAuditTasks();
      setStatusMessage(
        `已提交 ${result.items.length} 个任务到 ${selectedProvider}，其中 ${completedCount} 个已完成。`,
      );
    } catch {
      setStatusMessage(`使用 ${selectedProvider} 发起审查失败，请稍后重试。`);
    }
  }

  function handleRerun(rationale: string) {
    if (!selectedTask) {
      return;
    }

    const note = rationale.trim();

    setRows((currentRows) =>
      currentRows.map((row) =>
        row.taskId === selectedTask.taskId
          ? {
              ...row,
              executionState: "排队中",
              latestVerdict: "已请求重跑",
              latestScore: null,
              latestReviewRationale: note || row.latestReviewRationale || null,
              latestLog: [
                ...(Array.isArray(row.latestLog)
                  ? row.latestLog
                  : row.latestLog
                    ? [row.latestLog]
                    : []),
                `[复核] 已请求重跑${note ? `：${note}` : ""}`,
              ],
            }
          : row,
      ),
    );
    setStatusMessage(`${selectedTask.taskName} 已加入重跑队列。`);
  }

  return (
    <main
      style={{
        background:
          "radial-gradient(circle at top, rgba(14, 165, 233, 0.14), transparent 42%), #f1f5f9",
        minHeight: "100vh",
        padding: "40px 24px 56px",
      }}
    >
      <div
        style={{
          margin: "0 auto",
          maxWidth: "1120px",
        }}
      >
        <header
          style={{
            marginBottom: "24px",
          }}
        >
          <p
            style={{
              color: "#0f766e",
              fontSize: "0.85rem",
              fontWeight: 800,
              letterSpacing: "0.08em",
              margin: 0,
              textTransform: "uppercase",
            }}
          >
            批量审查工作台
          </p>
          <h1
            style={{
              color: "#0f172a",
              fontSize: "clamp(2rem, 4vw, 3.3rem)",
              lineHeight: 1.05,
              margin: "10px 0 12px",
            }}
          >
            QA 报告批量审查台
          </h1>
          <p
            style={{
              color: "#475569",
              fontSize: "1rem",
              lineHeight: 1.6,
              margin: 0,
              maxWidth: "760px",
            }}
          >
            在控制条和任务表之外补齐任务详情、日志查看和人工审查动作，让页面形成可本地演示的最小审查闭环。
          </p>
        </header>

        <div
          style={{
            display: "grid",
            gap: "20px",
          }}
        >
          <ImportPanel onImported={handleImported} />
          <ControlBar
            concurrency={concurrency}
            isLoading={false}
            onConcurrencyChange={(value) => setConcurrency(Math.max(1, value || 1))}
            onProviderChange={(provider) => {
              setSelectedProvider(provider);
              setStatusMessage(`当前已选择 ${provider}，下一次开始审查会按该配置提交。`);
            }}
            onStartReview={() => {
              void handleStartReview();
            }}
            providerConfig={providerConfig}
            queueConfig={queueConfig}
            selectedProvider={selectedProvider}
          />
          <TaskTable rows={rows} />

          <section
            aria-label="任务详情工作区"
            style={{
              display: "grid",
              gap: "20px",
            }}
          >
            <div
              style={{
                alignItems: "center",
                display: "flex",
                flexWrap: "wrap",
                gap: "12px",
                justifyContent: "space-between",
              }}
            >
              <div>
                <h2
                  style={{
                    color: "#0f172a",
                    fontSize: "1.15rem",
                    margin: 0,
                  }}
                >
                  任务详情工作区
                </h2>
                <p
                  style={{
                    color: "#64748b",
                    margin: "6px 0 0",
                  }}
                >
                  本地样例先串起详情、日志和人工审查操作，不依赖完整后端联调。
                </p>
              </div>

              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  gap: "10px",
                }}
              >
                {rows.map((row) => (
                  <button
                    aria-label={formatTaskIdentity(row)}
                    key={row.taskId ?? row.taskName}
                    onClick={() => setSelectedTaskId(row.taskId ?? null)}
                    style={{
                      background:
                        row.taskId === selectedTask?.taskId ? "#0f766e" : "#ffffff",
                      border:
                        row.taskId === selectedTask?.taskId
                          ? "1px solid #0f766e"
                          : "1px solid #cbd5e1",
                      borderRadius: "999px",
                      color:
                        row.taskId === selectedTask?.taskId ? "#ffffff" : "#0f172a",
                      cursor: "pointer",
                      fontSize: "0.9rem",
                      fontWeight: 700,
                      padding: "10px 14px",
                    }}
                    type="button"
                  >
                    {formatTaskIdentity(row)}
                  </button>
                ))}
              </div>
            </div>

            <p
              style={{
                background: "#ecfeff",
                border: "1px solid #bae6fd",
                borderRadius: "14px",
                color: "#155e75",
                margin: 0,
                padding: "12px 14px",
              }}
            >
              {statusMessage}
            </p>

            {selectedTask ? (
              <div
                style={{
                  display: "grid",
                  gap: "20px",
                  gridTemplateColumns: "minmax(0, 1.3fr) minmax(320px, 0.9fr)",
                }}
              >
                <TaskDetail task={selectedTask} />
                <ReviewPanel
                  onAccept={(rationale) => {
                    void handleReview("人工确认通过", rationale);
                  }}
                  onReject={(rationale) => {
                    void handleReview("人工确认退回", rationale);
                  }}
                  onRerun={handleRerun}
                />
                <div style={{ gridColumn: "1 / -1" }}>
                  <LogViewer logs={selectedTask.latestLog} />
                </div>
              </div>
            ) : null}
          </section>
        </div>
      </div>
    </main>
  );
}

function selectPreferredTask(rows: AuditTaskRow[]): AuditTaskRow | null {
  if (rows.length === 0) {
    return null;
  }

  return [...rows].sort((left, right) => {
    const leftRunId = left.latestRunId ?? -1;
    const rightRunId = right.latestRunId ?? -1;
    if (leftRunId !== rightRunId) {
      return rightRunId - leftRunId;
    }

    const leftTaskId = left.taskId ?? -1;
    const rightTaskId = right.taskId ?? -1;
    return rightTaskId - leftTaskId;
  })[0];
}
