import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { jest } from "@jest/globals";
import App from "./App";

describe("App integration", () => {
  const originalFetch = global.fetch;

  afterEach(() => {
    jest.restoreAllMocks();
    global.fetch = originalFetch;
  });

  it("prefers the newest run when duplicate task names exist", async () => {
    global.fetch = jest.fn(async (input: RequestInfo | URL) => {
      const url = String(input);

      if (url === "/api/audits/queue-config") {
        return {
          ok: true,
          json: async () => ({
            max_workers: 1,
            pending_count: 0,
            active_count: 0,
            submitted_count: 1,
          }),
        } as Response;
      }

      if (url === "/api/audits/provider-config") {
        return {
          ok: true,
          json: async () => ({
            currentProvider: "deepseek",
            providers: {
              cli: { configured: true, missing: [] },
              openai: { configured: false, missing: ["OPENAI_API_KEY"] },
              claude: { configured: false, missing: ["ANTHROPIC_API_KEY"] },
              deepseek: { configured: true, missing: [] },
            },
          }),
        } as Response;
      }

      if (url === "/api/audits/tasks") {
        return {
          ok: true,
          json: async () => ({
            items: [
              {
                taskId: 7,
                taskName: "task-real",
                readinessState: "missing_refine_test",
                executionState: "未开始",
                qaReportState: "已提供",
                taskRootPath: "/tmp/task-real/workspace-old",
                latestVerdict: "旧任务无结论",
              },
              {
                taskId: 8,
                taskName: "task-real",
                readinessState: "ready",
                executionState: "待人工复核",
                qaReportState: "已提供",
                taskRootPath: "/tmp/task-real/workspace-new",
                latestRunId: 88,
                latestProvider: "deepseek",
                latestModel: "deepseek-v4-flash",
                latestVerdict: "FAIL",
                latestScore: null,
                latestSummary: "这是重复任务名下最新 run 的摘要。",
                latestLog: "第一行中文日志\n第二行中文日志",
                latestReviewDecision: "人工确认退回",
                latestReviewRationale: "请补充调整依据",
              },
            ],
          }),
        } as Response;
      }

      throw new Error(`unexpected fetch: ${url}`);
    }) as typeof fetch;

    render(<App />);

    await waitFor(() =>
      expect(screen.getByText("这是重复任务名下最新 run 的摘要。")).toBeInTheDocument(),
    );
    expect(screen.getByText("/tmp/task-real/workspace-new")).toBeInTheDocument();
    expect(screen.queryByText("/tmp/task-real/workspace-old")).not.toBeInTheDocument();
    expect(screen.getByText(/第一行中文日志/)).toBeInTheDocument();
    expect(screen.getByText("请补充调整依据")).toBeInTheDocument();
  });

  it("starts audits with the currently selected provider", async () => {
    const fetchMock = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);

      if (url === "/api/audits/queue-config") {
        return {
          ok: true,
          json: async () => ({
            max_workers: 2,
            pending_count: 0,
            active_count: 0,
            submitted_count: 2,
          }),
        } as Response;
      }

      if (url === "/api/audits/provider-config") {
        return {
          ok: true,
          json: async () => ({
            currentProvider: "cli",
            providers: {
              cli: { configured: true, missing: [] },
              openai: { configured: true, missing: [] },
              claude: { configured: false, missing: ["ANTHROPIC_API_KEY"] },
              deepseek: { configured: true, missing: [] },
            },
          }),
        } as Response;
      }

      if (url === "/api/audits/tasks") {
        return {
          ok: true,
          json: async () => ({
            items: [
              {
                taskId: 1,
                taskName: "a1-dd-financial-reconciliation",
                readinessState: "ready",
                executionState: "idle",
                qaReportState: "已提供",
                taskRootPath: "/tmp/batch-qa-audit/a1-dd-financial-reconciliation",
                latestRunId: 101,
                latestVerdict: "人工确认通过",
                latestSummary: "旧摘要",
                latestLog: "[audit] opened qa_report.md",
                latestReviewRationale: "旧备注",
              },
              {
                taskId: 2,
                taskName: "a1-dd-variance-followup",
                readinessState: "待预加载",
                executionState: "queued",
                qaReportState: "缺失",
                taskRootPath: "/tmp/batch-qa-audit/a1-dd-variance-followup",
                latestRunId: 102,
                latestVerdict: "pending",
                latestSummary: "旧摘要2",
                latestLog: "[audit] waiting",
                latestReviewRationale: null,
              },
            ],
          }),
        } as Response;
      }

      if (url === "/api/audits/start" && init?.method === "POST") {
        return {
          ok: true,
          json: async () => ({
            items: [
              {
                taskId: 1,
                runId: 201,
                status: "completed",
                executionState: "待人工复核",
              },
              {
                taskId: 2,
                runId: 202,
                status: "completed",
                executionState: "待人工复核",
              },
            ],
          }),
        } as Response;
      }

      throw new Error(`unexpected fetch: ${url}`);
    });

    global.fetch = fetchMock as typeof fetch;

    render(<App />);

    await waitFor(() =>
      expect(screen.getByText("当前审查通道：cli")).toBeInTheDocument(),
    );

    fireEvent.change(screen.getByRole("combobox", { name: "审查通道" }), {
      target: { value: "deepseek" },
    });
    fireEvent.click(screen.getByRole("button", { name: "开始审查" }));

    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/audits/start",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            taskIds: [1, 2],
            provider: "deepseek",
          }),
        }),
      ),
    );
  });

  it("imports zip archives, refreshes the task list, and focuses the latest imported task", async () => {
      let taskFetchCount = 0;
      let importRequestBody: BodyInit | null | undefined;

      global.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);

        if (url === "/api/audits/queue-config") {
          return {
            ok: true,
            json: async () => ({
              max_workers: 1,
              pending_count: 0,
              active_count: 0,
              submitted_count: 2,
            }),
          } as Response;
        }

        if (url === "/api/audits/provider-config") {
          return {
            ok: true,
            json: async () => ({
              currentProvider: "cli",
              providers: {
                cli: { configured: true, missing: [] },
                openai: { configured: false, missing: ["OPENAI_API_KEY"] },
                claude: { configured: false, missing: ["ANTHROPIC_API_KEY"] },
                deepseek: { configured: false, missing: ["DEEPSEEK_API_KEY"] },
              },
            }),
          } as Response;
        }

        if (url === "/api/audits/tasks") {
          taskFetchCount += 1;

          if (taskFetchCount === 1) {
            return {
              ok: true,
              json: async () => ({
                items: [
                  {
                    taskId: 21,
                    taskName: "existing-task",
                    readinessState: "ready",
                    executionState: "idle",
                    latestVerdict: "人工确认通过",
                    qaReportState: "已提供",
                    taskRootPath: "/tmp/tasks/existing-task",
                  },
                ],
              }),
            } as Response;
          }

          return {
            ok: true,
            json: async () => ({
              items: [
                {
                  taskId: 21,
                  taskName: "existing-task",
                  readinessState: "ready",
                  executionState: "idle",
                  latestVerdict: "人工确认通过",
                  qaReportState: "已提供",
                  taskRootPath: "/tmp/tasks/existing-task",
                },
                {
                  taskId: 32,
                  taskName: "finance-reconcile-b",
                  readinessState: "待预加载",
                  executionState: "未开始",
                  latestVerdict: "pending",
                  qaReportState: "已提供",
                  taskRootPath: "/tmp/tasks/finance-reconcile-b",
                },
              ],
            }),
          } as Response;
        }

        if (url === "/api/import-zips" && init?.method === "POST") {
          importRequestBody = init.body;

          return {
            ok: true,
            json: async () => ({
              items: [
                {
                  taskImport: {
                    id: 11,
                    zipName: "finance-reconcile-a.zip",
                    zipPath: "/tmp/imports/11-finance-reconcile-a.zip",
                    extractionPath: "/tmp/tasks/11/workspace",
                    taskRootPath: "/tmp/tasks/11/workspace/finance-reconcile-a",
                  },
                  auditTask: {
                    id: 31,
                    taskImportId: 11,
                    taskName: "finance-reconcile-a",
                    qaReportPresent: true,
                    readinessState: "待预加载",
                    executionState: "未开始",
                  },
                },
                {
                  taskImport: {
                    id: 12,
                    zipName: "finance-reconcile-b.zip",
                    zipPath: "/tmp/imports/12-finance-reconcile-b.zip",
                    extractionPath: "/tmp/tasks/12/workspace",
                    taskRootPath: "/tmp/tasks/12/workspace/finance-reconcile-b",
                  },
                  auditTask: {
                    id: 32,
                    taskImportId: 12,
                    taskName: "finance-reconcile-b",
                    qaReportPresent: true,
                    readinessState: "待预加载",
                    executionState: "未开始",
                  },
                },
              ],
            }),
          } as Response;
        }

        throw new Error(`unexpected fetch: ${url}`);
      }) as typeof fetch;

      render(<App />);

      const fileInput = await screen.findByLabelText("选择 ZIP 题包");
      const fileA = new File(["a"], "finance-reconcile-a.zip", { type: "application/zip" });
      const fileB = new File(["b"], "finance-reconcile-b.zip", { type: "application/zip" });

      fireEvent.change(fileInput, { target: { files: [fileA, fileB] } });
      fireEvent.click(screen.getByRole("button", { name: "开始导入" }));

      await waitFor(() =>
        expect(
          screen.getByText("已完成 2 个题包导入，可继续发起批量审查。"),
        ).toBeInTheDocument(),
      );
      expect(importRequestBody).toBeInstanceOf(FormData);
      expect((importRequestBody as FormData).getAll("files")).toEqual([fileA, fileB]);
      expect(taskFetchCount).toBeGreaterThanOrEqual(2);
      expect(screen.getByRole("heading", { name: "finance-reconcile-b" })).toBeInTheDocument();
      expect(screen.getByText("/tmp/tasks/finance-reconcile-b")).toBeInTheDocument();
      expect(screen.queryByText("/tmp/tasks/existing-task")).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: "finance-reconcile-b · #32" })).toHaveStyle({
        background: "#0f766e",
      });
    });

  it("falls back to the preferred refreshed task when the latest imported task is missing", async () => {
    let taskFetchCount = 0;

    global.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);

      if (url === "/api/audits/queue-config") {
        return {
          ok: true,
          json: async () => ({
            max_workers: 1,
            pending_count: 0,
            active_count: 0,
            submitted_count: 2,
          }),
        } as Response;
      }

      if (url === "/api/audits/provider-config") {
        return {
          ok: true,
          json: async () => ({
            currentProvider: "cli",
            providers: {
              cli: { configured: true, missing: [] },
              openai: { configured: false, missing: ["OPENAI_API_KEY"] },
              claude: { configured: false, missing: ["ANTHROPIC_API_KEY"] },
              deepseek: { configured: false, missing: ["DEEPSEEK_API_KEY"] },
            },
          }),
        } as Response;
      }

      if (url === "/api/audits/tasks") {
        taskFetchCount += 1;

        if (taskFetchCount === 1) {
          return {
            ok: true,
            json: async () => ({
              items: [
                {
                  taskId: 21,
                  taskName: "existing-task",
                  readinessState: "ready",
                  executionState: "idle",
                  latestVerdict: "人工确认通过",
                  qaReportState: "已提供",
                  taskRootPath: "/tmp/tasks/existing-task",
                  latestRunId: 210,
                  latestSummary: "当前选中的旧任务",
                },
                {
                  taskId: 22,
                  taskName: "secondary-task",
                  readinessState: "待预加载",
                  executionState: "未开始",
                  latestVerdict: "pending",
                  qaReportState: "已提供",
                  taskRootPath: "/tmp/tasks/secondary-task",
                  latestRunId: 205,
                },
              ],
            }),
          } as Response;
        }

        return {
          ok: true,
          json: async () => ({
            items: [
              {
                taskId: 21,
                taskName: "existing-task",
                readinessState: "ready",
                executionState: "idle",
                latestVerdict: "人工确认通过",
                qaReportState: "已提供",
                taskRootPath: "/tmp/tasks/existing-task",
                latestRunId: 210,
                latestSummary: "当前选中的旧任务",
              },
              {
                taskId: 45,
                taskName: "preferred-refresh-task",
                readinessState: "ready",
                executionState: "待人工复核",
                latestVerdict: "FAIL",
                qaReportState: "已提供",
                taskRootPath: "/tmp/tasks/preferred-refresh-task",
                latestRunId: 450,
                latestSummary: "刷新后应回退选中这个任务",
              },
            ],
          }),
        } as Response;
      }

      if (url === "/api/import-zips" && init?.method === "POST") {
        return {
          ok: true,
          json: async () => ({
            items: [
              {
                taskImport: {
                  id: 12,
                  zipName: "finance-reconcile-missing.zip",
                  zipPath: "/tmp/imports/12-finance-reconcile-missing.zip",
                  extractionPath: "/tmp/tasks/12/workspace",
                  taskRootPath: "/tmp/tasks/12/workspace/finance-reconcile-missing",
                },
                auditTask: {
                  id: 32,
                  taskImportId: 12,
                  taskName: "finance-reconcile-missing",
                  qaReportPresent: true,
                  readinessState: "待预加载",
                  executionState: "未开始",
                },
              },
            ],
          }),
        } as Response;
      }

      throw new Error(`unexpected fetch: ${url}`);
    }) as typeof fetch;

    render(<App />);

    await waitFor(() =>
      expect(screen.getByRole("button", { name: "existing-task · #21" })).toBeInTheDocument(),
    );
    fireEvent.click(screen.getByRole("button", { name: "existing-task · #21" }));
    expect(screen.getByRole("heading", { name: "existing-task" })).toBeInTheDocument();

    const fileInput = screen.getByLabelText("选择 ZIP 题包");
    const missingZip = new File(["missing"], "finance-reconcile-missing.zip", {
      type: "application/zip",
    });

    fireEvent.change(fileInput, { target: { files: [missingZip] } });
    fireEvent.click(screen.getByRole("button", { name: "开始导入" }));

    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "preferred-refresh-task" })).toBeInTheDocument(),
    );
    expect(screen.getByText("/tmp/tasks/preferred-refresh-task")).toBeInTheDocument();
    expect(
      screen.getByText("已完成 1 个题包导入，可继续发起批量审查。"),
    ).toBeInTheDocument();
  });

  it("keeps the current task details when zip import fails", async () => {
    global.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);

      if (url === "/api/audits/queue-config") {
        return {
          ok: true,
          json: async () => ({
            max_workers: 1,
            pending_count: 0,
            active_count: 0,
            submitted_count: 1,
          }),
        } as Response;
      }

      if (url === "/api/audits/provider-config") {
        return {
          ok: true,
          json: async () => ({
            currentProvider: "cli",
            providers: {
              cli: { configured: true, missing: [] },
              openai: { configured: false, missing: ["OPENAI_API_KEY"] },
              claude: { configured: false, missing: ["ANTHROPIC_API_KEY"] },
              deepseek: { configured: false, missing: ["DEEPSEEK_API_KEY"] },
            },
          }),
        } as Response;
      }

      if (url === "/api/audits/tasks") {
        return {
          ok: true,
          json: async () => ({
            items: [
              {
                taskId: 21,
                taskName: "existing-task",
                readinessState: "ready",
                executionState: "idle",
                latestVerdict: "人工确认通过",
                qaReportState: "已提供",
                taskRootPath: "/tmp/tasks/existing-task",
                latestSummary: "当前任务详情摘要",
              },
              {
                taskId: 22,
                taskName: "backup-task",
                readinessState: "待预加载",
                executionState: "未开始",
                latestVerdict: "pending",
                qaReportState: "已提供",
                taskRootPath: "/tmp/tasks/backup-task",
              },
            ],
          }),
        } as Response;
      }

      if (url === "/api/import-zips" && init?.method === "POST") {
        return {
          ok: false,
          json: async () => ({
            detail: "invalid zip archive",
          }),
        } as Response;
      }

      throw new Error(`unexpected fetch: ${url}`);
    }) as typeof fetch;

    render(<App />);

    await waitFor(() =>
      expect(screen.getByRole("button", { name: "existing-task · #21" })).toBeInTheDocument(),
    );
    fireEvent.click(screen.getByRole("button", { name: "existing-task · #21" }));
    expect(screen.getByRole("heading", { name: "existing-task" })).toBeInTheDocument();

    const fileInput = screen.getByLabelText("选择 ZIP 题包");
    const brokenZip = new File(["broken"], "broken.zip", { type: "application/zip" });

    fireEvent.change(fileInput, { target: { files: [brokenZip] } });
    fireEvent.click(screen.getByRole("button", { name: "开始导入" }));

    await waitFor(() =>
      expect(
        screen.getByRole("alert"),
      ).toHaveTextContent("导入失败：ZIP 压缩包无效，请确认题包文件完整后重试。"),
    );
    expect(screen.getByRole("heading", { name: "existing-task" })).toBeInTheDocument();
    expect(screen.getByText("/tmp/tasks/existing-task")).toBeInTheDocument();
    expect(screen.getByText("当前任务详情摘要")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "backup-task" })).not.toBeInTheDocument();
  });

  it("switches task details and submits a review through the local interaction loop", async () => {
    let taskFetchCount = 0;

    global.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);

      if (url === "/api/audits/queue-config") {
        return {
          ok: true,
          json: async () => ({
            max_workers: 2,
            pending_count: 0,
            active_count: 0,
            submitted_count: 2,
          }),
        } as Response;
      }

      if (url === "/api/audits/provider-config") {
        return {
          ok: true,
          json: async () => ({
            currentProvider: "openai",
            providers: {
              cli: { configured: true, missing: [] },
              openai: { configured: true, missing: [] },
              claude: { configured: false, missing: ["ANTHROPIC_API_KEY"] },
              deepseek: { configured: false, missing: ["DEEPSEEK_API_KEY"] },
            },
          }),
        } as Response;
      }

      if (url === "/api/audits/tasks") {
        taskFetchCount += 1;
        return {
          ok: true,
          json: async () => ({
            items: [
              {
                taskId: 1,
                taskName: "a1-dd-financial-reconciliation",
                readinessState: "ready",
                executionState: "idle",
                qaReportState: "已提供",
                taskRootPath: "/tmp/batch-qa-audit/a1-dd-financial-reconciliation",
                latestRunId: 101,
                latestVerdict: "人工确认通过",
                latestSummary: "旧摘要",
                latestLog: "[audit] opened qa_report.md",
                latestReviewRationale: "抽检结果稳定，可继续进入导出。",
              },
              {
                taskId: 2,
                taskName: "a1-dd-variance-followup",
                readinessState: "待预加载",
                executionState: "queued",
                qaReportState: "缺失",
                taskRootPath: "/tmp/batch-qa-audit/a1-dd-variance-followup",
                latestRunId: 102,
                latestVerdict: taskFetchCount >= 2 ? "人工确认退回" : "pending",
                latestSummary: taskFetchCount >= 2 ? "已由后端刷新为退回。" : "待补充",
                latestLog: "[audit] waiting for preload assets before rerun",
                latestReviewRationale: taskFetchCount >= 2 ? "请补充失败原因" : null,
              },
            ],
          }),
        } as Response;
      }

      if (url === "/api/runs/102/review" && init?.method === "POST") {
        return {
          ok: true,
          json: async () => ({
            id: 1,
            auditRunId: 102,
            decision: "人工确认退回",
            rationale: "请补充失败原因",
            createdAt: "2026-06-20T00:00:00Z",
          }),
        } as Response;
      }

      throw new Error(`unexpected fetch: ${url}`);
    }) as typeof fetch;

    render(<App />);

    expect(
      screen.getByRole("heading", { name: "任务详情工作区" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("/tmp/batch-qa-audit/a1-dd-financial-reconciliation"),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByText("当前审查通道：openai")).toBeInTheDocument(),
    );

    fireEvent.change(screen.getByRole("combobox", { name: "审查通道" }), {
      target: { value: "cli" },
    });

    expect(screen.getByRole("combobox", { name: "审查通道" })).toHaveValue("cli");
    expect(screen.getByText("当前审查通道：cli")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /a1-dd-variance-followup/ }));

    expect(
      screen.getByText("/tmp/batch-qa-audit/a1-dd-variance-followup"),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByRole("textbox", { name: "备注" }), {
      target: { value: "请补充失败原因" },
    });
    fireEvent.click(screen.getByRole("button", { name: "标记退回" }));

    await waitFor(() =>
      expect(
        screen.getByText("a1-dd-variance-followup 已同步提交 人工确认退回。"),
      ).toBeInTheDocument(),
    );
    expect(screen.getAllByText("人工确认退回").length).toBeGreaterThan(0);
  });
});
