# 后端说明

本目录是批量 QA 审查工作台的后端。它负责：

- 导入题目 zip
- 检查 preload 就绪状态
- 启动审查 runner
- 持久化审查运行与人工复核
- 导出任务 CSV

## 安装与测试

建议在本目录使用独立虚拟环境：

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install '.[dev]'
cp ../.env.example ../.env
python3 -m pytest tests/test_parser.py tests/test_reviews.py -q
python3 -m pytest tests/test_models.py -q
python3 -m pytest -q
```

建议先执行 `cp ../.env.example ../.env`，再把实际 Provider 密钥填到后端本地 `.env`。这些密钥只保留在后端本地环境中；前端通过 `/api/audits/provider-config` 只能看到是否已配置以及缺失哪些环境变量，不会返回真实密钥。
前端里的 Provider 选择会作为 `POST /api/audits/start` 的本次启动参数传给后端，用来覆盖这一批任务的执行 Provider；它不会修改后端 `.env` 里的默认 Provider 配置。

## Source Root 覆盖

默认 preload 来源根目录是：

- `/Users/zhaojiaxiang/exam_item`
- `/Users/zhaojiaxiang/Documents/traj`

可以通过环境变量覆盖：

- `BATCH_QA_AUDIT_TRAJECTORY_ROOTS`
  轨迹 zip 搜索根目录
- `BATCH_QA_AUDIT_FAILING_INDEX_ROOTS`
  failing index JSON 搜索根目录
- `BATCH_QA_AUDIT_SOURCE_ROOTS`
  上面两类目录都未单独设置时使用的共享兜底值

优先级规则：

- 单独的 per-source 环境变量优先
- 未设置时回退到 `BATCH_QA_AUDIT_SOURCE_ROOTS`

## 审查 Runner 与队列

当前 runner 是一个轻量 subprocess 封装：

- `BATCH_QA_AUDIT_RUNNER_COMMAND`
  覆盖实际启动的审查命令，默认是 `codewiz-cc`
- runner 启动时会：
  - 使用 `task_root` 作为 `cwd`
  - 通过 `stdin` 写入固定 prompt `使用 qa-report-audit 技能审核 qa_report`
  - 注入环境变量：
    - `BATCH_QA_AUDIT_TASK_ROOT`
    - `BATCH_QA_AUDIT_PROMPT`
- 若命令不存在，结果会记录为 `process_failure`，同时把系统错误写入 session log

队列目前是基础版本：

- `BATCH_QA_AUDIT_QUEUE_MAX_WORKERS`
  控制展示层面的并发数配置
- 默认值为 `1`
- 目前设计优先保证串行稳定执行

## 人工复核与导出

### `POST /api/runs/{run_id}/review`

用于提交人工复核结果。

允许的 `decision` 只有两种：

- `人工确认通过`
- `人工确认退回`

行为约定：

- 非法 decision 返回 HTTP `400`
- 不存在的 `run_id` 返回 HTTP `404`
- 成功后写入 `review_decisions` 表，并返回持久化后的记录

### `GET /api/exports/tasks.csv`

导出当前任务快照。当前列包括：

- `task_name`
- `readiness_state`
- `execution_state`
- `latest_review_decision`

## `POST /api/audits/start`

这是当前最小可用的审查启动接口。

请求格式：

```json
{
  "taskIds": [1, 2, 3],
  "provider": "deepseek"
}
```

处理规则：

- 只处理传入的 `taskIds`
- `provider` 可选；传入时只覆盖这一次批量启动的执行 Provider
- 先根据 `task_root_path` 重新检查 preload 状态
- 只有当：
  - `ready = true`
  - 且 `qa_report_present = true`
  时，才会创建 `AuditRun` 并实际调用 runner
- 审查完成后：
  - `completed` -> `execution_state = 待人工复核`
  - 失败态 -> `execution_state = 失败`
- 不满足执行条件的任务不会创建 run，而是返回清晰的 `skipped_*` 状态

## `GET /api/preload/status`

用于检查单题 preload 是否可执行，以及来源是否冲突。

坏参数处理：

- 空白 `task_name` -> HTTP `400`
- 空白 `task_root_path` -> HTTP `400`
- 不存在的 `task_root_path` -> HTTP `404`
- 存在但不是目录的 `task_root_path` -> HTTP `400`

正常返回时，`reason` 只会是以下之一：

- `ready`
- `missing_refine_assets`
- `missing_refine_test`
- `source_conflict`

补充规则：

- `matchedArchivePath` 与 `matchedIndexPath` 独立判断
- archive / index 来源都按规范化后的真实路径去重
- 重叠 roots、`..` 别名路径、重复 roots 不会制造假冲突
- `build_refine_test` 只接受唯一匹配条目，且 `always_failing_tests` 必须是 `list[str]`

## 当前验证

- `python3 -m pytest tests/test_end_to_end.py -q` -> `4 passed`
- `python3 -m pytest tests/test_parser.py tests/test_reviews.py -q` -> `8 passed`
- `python3 -m pytest -q` -> `91 passed`
