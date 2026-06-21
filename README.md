# 批量 QA 审查工作台

这是一个面向本地使用的批量审查工作台，用来处理基于 `qa-report-audit` 技能的题目审查流程。当前版本已经打通了题目 zip 导入、预加载检查、审查执行、人工复核、CSV 导出，以及一个可本地演示的前端页面骨架。

## 当前能力

- 批量导入题目 zip，自动识别题目根目录。
- 检查 `qa_report.md`、`refine_traj/*.jsonl`、`refine_test.md` 是否齐全。
- 基于固定 source roots 做 preload 来源发现与冲突判断。
- 通过可配置 runner 启动审查命令，默认目标命令是 `codewiz-cc`。
- 持久化 `AuditRun` 和人工复核结果。
- 导出任务列表 CSV。
- 提供本地前端工作台，包含控制条、任务表、任务详情、日志面板和复核操作。

## 目录结构

- `backend/`
  后端服务，负责导入、状态检查、执行审查、人工复核和导出。
- `frontend/`
  前端页面，负责展示任务状态、详情和人工操作。
- `app_data/`
  本地运行数据目录，包含 SQLite、日志、导入产物等。

## 快速开始

以下命令默认都在项目根目录执行：

```bash
cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace
cp .env.example .env
```

### 1. 启动后端

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install '.[dev]'
python3 -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

首次启动前请先在仓库根目录复制 `.env.example` 为 `.env`，再把需要的 Provider 密钥填进 `.env`。密钥只保留在后端本地 `.env` 中，前端工作台只会展示各 Provider 是否已就绪，不会回显真实 key。
前端里的 Provider 选择会作为 `POST /api/audits/start` 的本次启动参数传给后端，用来覆盖这一批任务的执行 Provider；它不会修改后端 `.env` 里的默认 Provider 配置。

启动成功后可访问：

- 健康检查：`http://127.0.0.1:8000/api/health`

### 2. 启动前端

另开一个终端窗口：

```bash
cd /Users/zhaozhenyu/Downloads/batch-qa-audit-workspace/frontend
npm install
npm run dev
```

启动成功后访问：

- 前端页面：`http://127.0.0.1:5173`

开发模式下，前端会自动把 `/api/*` 请求代理到 `http://127.0.0.1:8000`。

### 3. 跑测试

后端测试：

```bash
cd backend
source .venv/bin/activate
python3 -m pytest -q
```

前端测试：

```bash
cd frontend
npm test -- --runInBand
```

前端构建：

```bash
npm run build
```

## 运行方式

- 日常开发：
  一个终端跑后端，一个终端跑前端。
- 只验证后端：
  进入 `backend/` 后跑 `pytest` 即可。
- 只验证前端：
  进入 `frontend/` 后跑 `npm test` 或 `npm run build`。

## 关键接口

- `POST /api/import-zips`
  导入一个或多个题目 zip。
- `GET /api/preload/status`
  检查单题 preload 就绪情况与来源冲突。
- `GET /api/audits/queue-config`
  查看当前队列配置。
- `GET /api/audits/provider-config`
  查看当前 Provider 以及各 Provider 的脱敏就绪状态。
- `POST /api/audits/start`
  按 `taskIds` 启动一批题目的审查，并可通过 `provider` 为本次请求临时覆盖执行 Provider。
- `POST /api/runs/{run_id}/review`
  提交人工复核结果。
- `GET /api/exports/tasks.csv`
  导出当前任务快照。

## 运行约束

- 审查固定 prompt 为 `使用 qa-report-audit 技能审核 qa_report`。
- 默认 source roots 为：
  - `/Users/zhaojiaxiang/exam_item`
  - `/Users/zhaojiaxiang/Documents/traj`
- 默认 runner command 为 `codewiz-cc`，可通过 `BATCH_QA_AUDIT_RUNNER_COMMAND` 覆盖。
- runner 以 `task_root` 作为 `cwd` 启动，并通过 `stdin` 发送审查 prompt。
- 若 runner 命令不存在，不会导致服务崩溃，而是记录为 `process_failure`。

## Build Notes

- 2026-06-19：完成基础前后端脚手架。
- 2026-06-20：完成后端配置、SQLite 模型、zip 导入、task root 检测。
- 2026-06-20：完成 preload 就绪检查、来源冲突识别、`refine_test.md` 生成约束。
- 2026-06-20：完成审查 runner、队列元数据和 `GET /api/audits/queue-config`。
- 2026-06-21：前端工作台补齐 Provider 选择与就绪状态展示，使用 `GET /api/audits/provider-config` 读取脱敏配置，并在 `POST /api/audits/start` 时把当前选择的 Provider 作为本次批量审查参数提交。
- 2026-06-20：完成人工复核持久化与 `GET /api/exports/tasks.csv`。
- 2026-06-20：完成前端控制条、任务表、详情区、日志面板和复核动作。
- 2026-06-20：完成最小端到端链路，已具备 `import -> start audit -> review -> export` 闭环。

## 当前验证结果

- 后端：`cd backend && python3 -m pytest -q` -> `91 passed`
- 前端测试：`cd frontend && npm test -- --runInBand` -> `6 suites passed, 9 tests passed`
- 前端构建：`cd frontend && npm run build` -> success

## 已知待优化项

- 后端仍有 `datetime.utcnow()` 的弃用 warning，后续可切换到带时区的 UTC 时间。
- `fastapi.testclient` 相关 warning 仍存在，但当前不影响测试通过。
