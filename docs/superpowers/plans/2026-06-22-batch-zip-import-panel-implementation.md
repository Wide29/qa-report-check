# 批量 ZIP 题包导入面板 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为批量审查工作台新增一个独立的多 ZIP 题包导入面板，让用户可以在页面内完成批量导入、自动刷新任务列表，并自动聚焦到刚导入的任务。

**Architecture:** 复用现有后端 `/api/import-zips` 接口，只在前端新增 `ImportPanel`、导入 API 与类型，以及 `App` 里的导入后刷新和自动选中逻辑。错误文案统一在前端收敛为中文，避免把英文后端错误直接暴露给用户。

**Tech Stack:** React, TypeScript, Jest, Testing Library, Vite, FastAPI existing import API

---

## File Structure

- Modify: `frontend/src/types.ts`
  新增导入结果相关类型，避免把 `any` 传进页面状态。
- Modify: `frontend/src/api.ts`
  新增 `importZipArchives(files: File[])`，并集中处理接口错误。
- Create: `frontend/src/components/ImportPanel.tsx`
  独立导入面板组件，负责文件选择、状态展示、导入触发与结果反馈。
- Create: `frontend/src/components/ImportPanel.test.tsx`
  覆盖面板的交互、禁用态、成功与失败展示。
- Modify: `frontend/src/App.tsx`
  接入导入面板、调用导入 API、刷新任务列表、自动选中新导入任务、更新页面状态消息。
- Modify: `frontend/src/App.integration.test.tsx`
  补充导入成功与导入失败的页面联动测试。
- Modify: `frontend/src/App.test.tsx`
  断言页面外壳新增“题包导入”区域。

## Workspace Note

当前工作区 `/Users/zhaozhenyu/Downloads/batch-qa-audit-workspace` 不是 `git` 仓库。计划中的 commit 步骤视作检查点名称，真正提交需要等项目进入仓库后再执行。

### Task 1: 补齐导入 API 与类型

**Files:**
- Modify: `frontend/src/types.ts`
- Modify: `frontend/src/api.ts`
- Test: `frontend/src/App.integration.test.tsx`

- [ ] **Step 1: 先写一个会失败的接口联动测试**

在 `frontend/src/App.integration.test.tsx` 里新增一个导入成功场景，先让测试表达目标行为：

```tsx
it("imports zip archives, refreshes tasks, and focuses the newest imported task", async () => {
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
          submitted_count: 0,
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
      taskFetchCount += 1;
      return {
        ok: true,
        json: async () => ({
          items:
            taskFetchCount === 1
              ? []
              : [
                  {
                    taskId: 31,
                    taskName: "finance-reconcile-a",
                    readinessState: "待预加载",
                    executionState: "未开始",
                    latestVerdict: "待生成结论",
                    qaReportState: "已提供",
                    taskRootPath: "/tmp/tasks/finance-reconcile-a",
                  },
                  {
                    taskId: 32,
                    taskName: "finance-reconcile-b",
                    readinessState: "待预加载",
                    executionState: "未开始",
                    latestVerdict: "待生成结论",
                    qaReportState: "已提供",
                    taskRootPath: "/tmp/tasks/finance-reconcile-b",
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

  const fileInput = await screen.findByLabelText("选择 ZIP 文件");
  const fileA = new File(["a"], "finance-reconcile-a.zip", { type: "application/zip" });
  const fileB = new File(["b"], "finance-reconcile-b.zip", { type: "application/zip" });

  fireEvent.change(fileInput, { target: { files: [fileA, fileB] } });
  fireEvent.click(screen.getByRole("button", { name: "开始导入" }));

  await waitFor(() =>
    expect(screen.getByText("本次成功导入 2 个题包。")).toBeInTheDocument(),
  );
  expect(screen.getByText("/tmp/tasks/finance-reconcile-b")).toBeInTheDocument();
});
```

- [ ] **Step 2: 运行测试，确认它先失败**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/frontend && npm test -- --runInBand src/App.integration.test.tsx`

Expected: FAIL，报错包含缺少导入面板、缺少 `选择 ZIP 文件`、或缺少 `/api/import-zips` 调用逻辑。

- [ ] **Step 3: 在类型与 API 层补最小实现**

先修改 `frontend/src/types.ts`，加入导入协议类型：

```ts
export type TaskImportRecord = {
  id: number;
  zipName: string;
  zipPath: string;
  extractionPath: string;
  taskRootPath?: string | null;
};

export type ImportedAuditTask = {
  id: number;
  taskImportId: number;
  taskName: string;
  qaReportPresent: boolean;
  readinessState: string;
  executionState: string;
};

export type ImportedTaskRecord = {
  taskImport: TaskImportRecord;
  auditTask: ImportedAuditTask;
};

export type ImportBatch = {
  items: ImportedTaskRecord[];
};
```

再修改 `frontend/src/api.ts`，新增导入方法与错误收敛：

```ts
export async function importZipArchives(files: File[]): Promise<ImportBatch> {
  const formData = new FormData();
  for (const file of files) {
    formData.append("files", file);
  }

  const response = await fetch("/api/import-zips", {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    let detail = "";
    try {
      const payload = (await response.json()) as { detail?: string };
      detail = typeof payload.detail === "string" ? payload.detail : "";
    } catch {
      detail = "";
    }

    throw new Error(detail || `题包导入失败：${response.status}`);
  }

  return (await response.json()) as ImportBatch;
}
```

- [ ] **Step 4: 再跑一次同一个测试，确认失败点前移**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/frontend && npm test -- --runInBand src/App.integration.test.tsx`

Expected: FAIL，但错误应从“缺少 API/类型”变成“缺少导入面板或页面导入逻辑”。

- [ ] **Step 5: 记录检查点**

Checkpoint label: `feat: add zip import api contract`

### Task 2: 新增独立的题包导入面板组件

**Files:**
- Create: `frontend/src/components/ImportPanel.tsx`
- Create: `frontend/src/components/ImportPanel.test.tsx`
- Modify: `frontend/src/api.ts`

- [ ] **Step 1: 先写组件测试**

在 `frontend/src/components/ImportPanel.test.tsx` 中新增三个核心测试：

```tsx
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { jest } from "@jest/globals";
import ImportPanel from "./ImportPanel";

it("disables the import action when no zip files are selected", () => {
  render(<ImportPanel onImported={async () => {}} />);

  expect(screen.getByRole("button", { name: "开始导入" })).toBeDisabled();
});

it("shows selected zip files and reports success", async () => {
  const handleImported = jest.fn(async () => {});

  render(<ImportPanel onImported={handleImported} />);

  const fileInput = screen.getByLabelText("选择 ZIP 文件");
  const fileA = new File(["a"], "task-a.zip", { type: "application/zip" });
  const fileB = new File(["b"], "task-b.zip", { type: "application/zip" });

  fireEvent.change(fileInput, { target: { files: [fileA, fileB] } });

  expect(screen.getByText("已选择 2 个文件")).toBeInTheDocument();
  expect(screen.getByText("task-a.zip")).toBeInTheDocument();
  expect(screen.getByText("task-b.zip")).toBeInTheDocument();
});

it("translates import errors into Chinese messages", async () => {
  render(<ImportPanel onImported={async () => { throw new Error("invalid zip archive"); }} />);

  const fileInput = screen.getByLabelText("选择 ZIP 文件");
  const file = new File(["x"], "broken.zip", { type: "application/zip" });

  fireEvent.change(fileInput, { target: { files: [file] } });
  fireEvent.click(screen.getByRole("button", { name: "开始导入" }));

  await waitFor(() =>
    expect(screen.getByText("上传文件不是有效的 ZIP 压缩包")).toBeInTheDocument(),
  );
});
```

- [ ] **Step 2: 运行组件测试，确认先失败**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/frontend && npm test -- --runInBand src/components/ImportPanel.test.tsx`

Expected: FAIL，报错包含缺少 `ImportPanel.tsx`。

- [ ] **Step 3: 编写最小组件实现**

创建 `frontend/src/components/ImportPanel.tsx`：

```tsx
import { useId, useState } from "react";
import type { ImportedTaskRecord } from "../types";
import { importZipArchives } from "../api";

type ImportPanelProps = {
  onImported: (items: ImportedTaskRecord[]) => Promise<void> | void;
};

const panelStyle = {
  background: "linear-gradient(180deg, #ffffff 0%, #f8fafc 100%)",
  border: "1px solid #dbe4f0",
  borderRadius: "18px",
  boxShadow: "0 18px 45px rgba(15, 23, 42, 0.08)",
  padding: "20px 24px",
};

export default function ImportPanel({ onImported }: ImportPanelProps) {
  const inputId = useId();
  const [files, setFiles] = useState<File[]>([]);
  const [isImporting, setIsImporting] = useState(false);
  const [message, setMessage] = useState("可一次选择多个 ZIP 题包，导入后会自动刷新任务列表。");

  async function handleImport() {
    if (files.length === 0 || isImporting) {
      return;
    }

    setIsImporting(true);
    setMessage(`正在导入 ${files.length} 个题包，请稍候...`);

    try {
      const result = await importZipArchives(files);
      await onImported(result.items);
      setFiles([]);
      setMessage(`本次成功导入 ${result.items.length} 个题包。`);
    } catch (error) {
      setMessage(localizeImportError(error));
    } finally {
      setIsImporting(false);
    }
  }

  return (
    <section aria-label="题包导入面板" style={panelStyle}>
      <h2 style={{ color: "#0f172a", fontSize: "1.1rem", margin: 0 }}>题包导入</h2>
      <p style={{ color: "#475569", lineHeight: 1.6, margin: "6px 0 0" }}>
        支持一次选择多个 ZIP 题包，导入完成后会自动刷新任务列表。
      </p>

      <div style={{ display: "grid", gap: "12px", marginTop: "16px" }}>
        <label htmlFor={inputId} style={{ color: "#1e293b", fontWeight: 600 }}>
          选择 ZIP 文件
        </label>
        <input
          id={inputId}
          accept=".zip,application/zip"
          disabled={isImporting}
          multiple
          onChange={(event) => {
            const nextFiles = Array.from(event.target.files ?? []).filter((file) =>
              file.name.toLowerCase().endsWith(".zip"),
            );
            setFiles(nextFiles);
          }}
          type="file"
        />

        <div style={{ color: "#334155" }}>
          {files.length === 0 ? "尚未选择文件" : `已选择 ${files.length} 个文件`}
        </div>

        {files.length > 0 ? (
          <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
            {files.map((file) => (
              <span
                key={file.name}
                style={{
                  background: "#ecfeff",
                  borderRadius: "999px",
                  color: "#155e75",
                  fontSize: "0.86rem",
                  padding: "8px 12px",
                }}
              >
                {file.name}
              </span>
            ))}
          </div>
        ) : null}

        <div style={{ display: "flex", flexWrap: "wrap", gap: "12px" }}>
          <button disabled={files.length === 0 || isImporting} onClick={() => void handleImport()} type="button">
            {isImporting ? "导入中..." : "开始导入"}
          </button>
          <button
            disabled={files.length === 0 || isImporting}
            onClick={() => setFiles([])}
            type="button"
          >
            清空已选文件
          </button>
        </div>

        <p style={{ color: "#155e75", margin: 0 }}>{message}</p>
      </div>
    </section>
  );
}

function localizeImportError(error: unknown): string {
  const message = error instanceof Error ? error.message : "题包导入失败，请稍后重试";
  if (message.includes("invalid zip archive")) {
    return "上传文件不是有效的 ZIP 压缩包";
  }
  if (message.includes("no task root detected")) {
    return "未在压缩包中识别到有效题目目录";
  }
  if (message.includes("multiple task roots detected")) {
    return "压缩包中识别到多个题目目录，请整理后重试";
  }
  if (message.includes("zip contains unsafe paths")) {
    return "压缩包包含不安全路径，已拒绝导入";
  }
  return message;
}
```

- [ ] **Step 4: 运行组件测试，确认它通过**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/frontend && npm test -- --runInBand src/components/ImportPanel.test.tsx`

Expected: PASS。

- [ ] **Step 5: 记录检查点**

Checkpoint label: `feat: add standalone zip import panel`

### Task 3: 在 App 中接入导入面板与自动聚焦逻辑

**Files:**
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/App.integration.test.tsx`
- Modify: `frontend/src/App.test.tsx`
- Create or Modify: `frontend/src/components/ImportPanel.tsx`

- [ ] **Step 1: 补充页面外壳与失败场景测试**

先扩充 `frontend/src/App.test.tsx`：

```tsx
expect(screen.getByRole("heading", { name: "题包导入", level: 2 })).toBeInTheDocument();
expect(screen.getByLabelText("选择 ZIP 文件")).toBeInTheDocument();
```

再给 `frontend/src/App.integration.test.tsx` 增加失败场景：

```tsx
it("keeps the current task detail when zip import fails", async () => {
  global.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);

    if (url === "/api/audits/queue-config") {
      return { ok: true, json: async () => ({ max_workers: 1, pending_count: 0, active_count: 0, submitted_count: 1 }) } as Response;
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
              taskId: 9,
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

    if (url === "/api/import-zips" && init?.method === "POST") {
      return {
        ok: false,
        json: async () => ({ detail: "invalid zip archive" }),
      } as Response;
    }

    throw new Error(`unexpected fetch: ${url}`);
  }) as typeof fetch;

  render(<App />);

  await waitFor(() =>
    expect(screen.getByText("/tmp/tasks/existing-task")).toBeInTheDocument(),
  );

  const fileInput = screen.getByLabelText("选择 ZIP 文件");
  const file = new File(["broken"], "broken.zip", { type: "application/zip" });
  fireEvent.change(fileInput, { target: { files: [file] } });
  fireEvent.click(screen.getByRole("button", { name: "开始导入" }));

  await waitFor(() =>
    expect(screen.getByText("上传文件不是有效的 ZIP 压缩包")).toBeInTheDocument(),
  );
  expect(screen.getByText("/tmp/tasks/existing-task")).toBeInTheDocument();
});
```

- [ ] **Step 2: 运行页面测试，确认它们先失败**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/frontend && npm test -- --runInBand src/App.test.tsx src/App.integration.test.tsx`

Expected: FAIL，报错包含 `App` 尚未接入 `ImportPanel` 或没有导入后自动选中逻辑。

- [ ] **Step 3: 在 App 中接线**

修改 `frontend/src/App.tsx`，关键改动如下：

```tsx
import ImportPanel from "./components/ImportPanel";
import type { ImportedTaskRecord } from "./types";

async function handleImported(items: ImportedTaskRecord[]) {
  await refreshAuditTasks();

  const latestImportedTaskId = items.at(-1)?.auditTask.id;
  if (typeof latestImportedTaskId === "number") {
    setSelectedTaskId(latestImportedTaskId);
  }

  setStatusMessage(`已完成 ${items.length} 个题包导入，可继续发起批量审查。`);
}
```

并在页面中把面板插到控制条上方：

```tsx
<ImportPanel
  onImported={async (items) => {
    await handleImported(items);
  }}
/>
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
```

这里不要把导入失败吞掉；失败提示由 `ImportPanel` 自己显示，`App` 只处理成功后的刷新与选中。

- [ ] **Step 4: 跑完整前端测试与构建**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/frontend && npm test -- --runInBand`

Expected: PASS，包含新增 `ImportPanel`、`App` 集成测试全部通过。

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/frontend && npm run build`

Expected: PASS，Vite 构建成功。

- [ ] **Step 5: 记录检查点**

Checkpoint label: `feat: wire zip import panel into audit workbench`

### Task 4: 做一轮实现后收尾检查

**Files:**
- Modify if needed: `frontend/src/components/ImportPanel.tsx`
- Modify if needed: `frontend/src/App.tsx`
- Test: `frontend/src/components/ImportPanel.test.tsx`
- Test: `frontend/src/App.integration.test.tsx`

- [ ] **Step 1: 核对 spec 覆盖点**

人工逐项核对以下要求是否已经被任务覆盖：

```text
1. 独立上传面板
2. 支持一次选择多个 zip
3. 导入成功提示
4. 导入失败中文提示
5. 导入后自动刷新任务列表
6. 导入后自动选中新任务
7. 导入中禁用交互
```

Expected: 所有条目都能在 `ImportPanel` 或 `App` 代码与测试中找到对应实现。

- [ ] **Step 2: 检查是否有英文漏到页面**

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace && rg -n "invalid zip archive|no task root detected|multiple task roots detected|zip contains unsafe paths|Import|Upload|Start Import" frontend/src`

Expected: 仅允许出现在错误映射逻辑或测试桩里，不应作为直接展示文案残留在页面组件中。

- [ ] **Step 3: 如发现问题，做最小修补并重跑关键测试**

若需要修补，优先修改以下代码：

```tsx
setMessage("可一次选择多个 ZIP 题包，导入后会自动刷新任务列表。");
setMessage(`正在导入 ${files.length} 个题包，请稍候...`);
setMessage(`本次成功导入 ${result.items.length} 个题包。`);
```

然后重跑关键测试：

Run: `cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/frontend && npm test -- --runInBand src/components/ImportPanel.test.tsx src/App.integration.test.tsx`

Expected: PASS。

- [ ] **Step 4: 记录最终检查点**

Checkpoint label: `chore: verify zip import panel end-to-end flow`
