# 批量 QA 审查工作台模型 Provider 直连设计

## 背景

当前工作台的审查执行链路只支持本地 CLI runner，默认命令是 `codewiz-cc`。这适合本地 agent 审查，但不适合直接切换到云端模型，例如 OpenAI、Claude、DeepSeek。

同时，现有 `qa-report-audit` 技能对证据约束非常严格：

- 必须检查 `qa_report.md`
- 必须检查 `refine_test.md`
- 必须审查所有 `refine_traj/*.jsonl`
- 多轨迹时必须区分共性根因与逐轨迹差异

因此，新方案不能只是把一句 prompt 发给模型，而必须先在本地收集完整证据，再把证据组织成结构化审查请求。

## 目标

- 支持三套独立模型接口：OpenAI、Claude、DeepSeek
- 保留现有 `cli` 模式，继续兼容 `codewiz-cc`
- 支持通过 `.env` 管理 provider、model、base URL、API key
- 保证云端模型审查仍满足 `qa-report-audit` 的全量轨迹审查要求
- 在批量运行场景下具备基本的超时、重试、审计留痕能力

## 非目标

- 不在前端页面中编辑或保存 API key
- 不在第一版中引入真实 API 集成测试作为默认测试
- 不在第一版中重做现有导入、preload、人工复核、CSV 导出流程
- 不在第一版中实现任意 provider 热插拔插件系统

## 总体方案

审查执行链路改造成“统一审查管线 + provider adapter”的结构：

1. 后端先本地读取并整理审查证据
2. 生成统一的审查载荷 `AuditPayload`
3. 根据 `runner_provider` 选择具体 adapter
4. provider adapter 负责调用对应模型接口
5. 审查结果统一解析为内部结构，再写入数据库与日志

第一版支持 4 种 runner provider：

- `cli`
- `openai`
- `claude`
- `deepseek`

其中：

- `cli` 继续复用现有 subprocess 模式
- `openai`、`claude`、`deepseek` 由后端直接发 HTTP 请求

## 证据驱动的两阶段审查

由于 `qa-report-audit` 要求审查所有轨迹，且多条 `.jsonl` 可能很长，直接把所有原始内容一次塞给模型会面临上下文过长、信息遗漏、结论不稳定的问题。

因此采用两阶段审查：

### 阶段 1：轨迹级分析

后端对每个 `refine_traj/*.jsonl` 单独构建轨迹级请求，输入至少包括：

- `task_name`
- `qa_report.md`
- `refine_test.md`
- 当前轨迹文件名
- 当前轨迹原文
- 固定审查规则

模型输出该轨迹的结构化分析结果，至少包含：

- `trajectory_file`
- `covers_failed_tests`
- `first_wrong_step`
- `agent_actual_output_summary`
- `failure_scope`
- `common_root_cause_candidate`
- `notes`

### 阶段 2：总审查分析

后端汇总所有轨迹级分析结果，再发起一次总审查请求。该请求输入包括：

- `qa_report.md`
- `refine_test.md`
- 所有轨迹级分析结果
- 审查规则摘要

模型输出最终审查结论，至少包含：

- `verdict`
- `score`
- `summary`
- `findings`
- `per_test_assessment`
- `corpus_coverage_statement`

这样可以确保：

- 每条轨迹都被审查
- 多轨迹共性与差异有单独分析位
- 最终 verdict 基于全量语料，而不是单条轨迹

## 审查规则约束

后端在构建模型请求时必须显式写入以下规则，避免模型自由发挥：

- 必须审查所有 `refine_traj/*.jsonl`
- 不得把单条轨迹当作全部证据
- `refine_test.md` 可能是跨运行聚合失败列表
- 若存在共性根因，可以合并说明
- 若不同轨迹首个错误步骤不同，必须逐轨迹解释
- 若 `qa_report.md` 缺失 `refine_test.md` 中任一失败项，最终 verdict 应为退回

## 配置设计

通过项目根目录 `.env` 为后端提供运行配置。

### 通用配置

```env
BATCH_QA_AUDIT_RUNNER_PROVIDER=cli
BATCH_QA_AUDIT_RUNNER_TIMEOUT_SECONDS=1800
BATCH_QA_AUDIT_MODEL_MAX_RETRIES=3
```

### OpenAI 配置

```env
OPENAI_API_KEY=
OPENAI_MODEL=
OPENAI_BASE_URL=https://api.openai.com/v1
```

### Claude 配置

```env
ANTHROPIC_API_KEY=
ANTHROPIC_MODEL=
ANTHROPIC_BASE_URL=https://api.anthropic.com
```

### DeepSeek 配置

```env
DEEPSEEK_API_KEY=
DEEPSEEK_MODEL=
DEEPSEEK_BASE_URL=https://api.deepseek.com
```

配置规则：

- 当前选中的 provider 只校验自己对应的配置项
- 未选中的 provider 允许留空
- 缺少必填 key 或 model 时，在启动审查前直接报错
- `cli` 模式不依赖上述云端密钥

## 后端结构调整

### 配置层

`Settings` 需要新增：

- `runner_provider`
- `runner_timeout_seconds`
- `model_max_retries`
- `openai_api_key`
- `openai_model`
- `openai_base_url`
- `anthropic_api_key`
- `anthropic_model`
- `anthropic_base_url`
- `deepseek_api_key`
- `deepseek_model`
- `deepseek_base_url`

同时需要增加 `.env` 加载能力。

### runner 层

当前 `run_audit()` 需要拆分成：

- 审查证据收集
- 统一 payload 构建
- provider 选择
- provider 调用
- 结果解析与日志落盘

建议结构：

- `app/services/evidence.py`
  负责读取 `qa_report.md`、`refine_test.md`、`refine_traj/*.jsonl`
- `app/services/providers/base.py`
  定义 provider 调用接口
- `app/services/providers/cli.py`
  CLI provider
- `app/services/providers/openai.py`
  OpenAI provider
- `app/services/providers/claude.py`
  Claude provider
- `app/services/providers/deepseek.py`
  DeepSeek provider
- `app/services/runner.py`
  保留为统一入口，编排审查流程

### HTTP 调用层

第一版建议统一用 `httpx` 发请求，不额外引入三家 SDK。原因：

- 配置字段统一
- provider 结构更一致
- 更容易测试
- 后续接入新 provider 成本更低

## Provider 请求适配

业务层统一生产 `AuditPayload`，provider adapter 负责转换：

- OpenAI：转换为 `chat/completions` 风格请求
- Claude：转换为 `messages` 风格请求
- DeepSeek：转换为其 chat 风格请求

业务层不感知三家接口的字段细节，只接收统一解析后的结果。

## 结果落库与审计留痕

`AuditRun` 建议扩展以下字段，或以兼容方式增加关联记录：

- `provider`
- `model`
- `request_id`
- `verdict`
- `score`
- `summary`
- `raw_response_path`
- `evidence_manifest_path`

其中：

- `raw_response_path` 保存模型原始返回文本
- `evidence_manifest_path` 保存本次审查喂给模型的证据清单

这样后续可以追溯：

- 用了哪家模型
- 用了哪个 model
- 审查时包含了哪些轨迹
- 模型原始输出是什么

## 失败处理与重试

### 可重试错误

以下情况自动重试 2 到 3 次：

- 请求超时
- HTTP 429
- HTTP 5xx
- 网络瞬时失败

### 不可重试错误

以下情况直接失败：

- API key 缺失
- 鉴权失败
- model 名称非法
- provider 未配置

### 结构化输出修复

如果模型成功返回，但不满足约定结构：

- 触发一次格式修复重试
- 明确要求仅返回指定 JSON 结构

若仍不合规，则标记为执行失败并保留原始响应日志。

## 前端行为

前端不保存密钥，也不直接编辑 `.env`。

前端只负责：

- 展示当前 provider
- 展示当前 model
- 展示 provider 是否已配置
- 允许用户选择本次运行使用哪个 provider

如果后续需要允许前端切换 model，允许提交 provider 和 model 名称，但密钥仍只从后端环境变量读取。

## 回退模式

保留 `cli` 模式作为正式回退路径。

好处：

- 三家云端模型未配置时仍能工作
- 可以逐步迁移，不打断原有流程
- 便于对比本地 agent 审查与云端模型审查效果

## API 行为预期

现有 `POST /api/audits/start` 保持外部接口不变，但内部行为升级：

- 读取当前 provider 配置
- 对每个任务收集证据
- 调用对应 provider
- 解析结构化结果
- 写入运行记录和日志

如 provider 配置缺失，应返回清晰的失败状态，而不是服务崩溃。

可选增加只读接口用于前端展示当前配置状态，例如：

- `GET /api/audits/provider-config`

返回内容只包含：

- 当前 provider
- 当前 model
- 各 provider 是否已完成必要配置

不得返回真实 API key。

## 测试策略

### 单元测试

覆盖：

- `.env` 配置读取
- provider 选择逻辑
- 统一 payload 组装
- provider 响应解析
- 错误分类与重试决策

### Provider 测试

通过伪造 HTTP 响应覆盖：

- OpenAI 正常返回
- Claude 正常返回
- DeepSeek 正常返回
- 超时
- 429
- 5xx
- 返回结构不完整

### Runner 测试

覆盖：

- 全量轨迹被枚举
- 两阶段审查按顺序执行
- 失败后日志正确落盘
- 配置错误时返回清晰状态

### 端到端测试

用 mock provider 跑完整链路，确认：

- `import -> preload -> audit -> review -> export`

在新 runner 架构下仍然可用。

默认测试不依赖真实云端 API key，也不消耗实际模型额度。

## 实施顺序建议

1. 扩展配置层，支持 `.env` 与 provider 基础字段
2. 为当前 `cli` runner 套入统一 provider 接口
3. 新增证据收集与统一 payload
4. 实现 OpenAI provider
5. 实现 Claude provider
6. 实现 DeepSeek provider
7. 扩展落库字段与日志留痕
8. 增加前端 provider 配置展示
9. 补齐单元测试、provider 测试、端到端测试

## 风险与决策

### 风险 1：轨迹太长导致请求过大

应对：

- 采用两阶段审查
- 必要时在轨迹级请求前增加本地裁剪或摘要逻辑

### 风险 2：三家接口格式差异较大

应对：

- 业务层统一 payload
- 差异只放在 provider adapter

### 风险 3：模型不稳定输出结构化结果

应对：

- 约束返回格式
- 增加格式修复重试
- 保留原始响应日志

### 风险 4：配置错误导致批量任务整体失败

应对：

- 启动审查前做 provider 配置预检查
- 前端展示当前配置是否就绪

## 验收标准

- 可以通过 `.env` 选择 `cli`、`openai`、`claude`、`deepseek`
- 选中某个云端 provider 时，后端能正确读取其 key、model、base URL
- 每次审查都能确认所有 `refine_traj/*.jsonl` 被纳入证据
- 最终运行记录能追溯 provider、model、原始输出与证据清单
- provider 缺配、超时、429、5xx 都能返回稳定状态
- 原有 `cli` 路径仍然可用

## 当前状态说明

本文档已写入工作区，但当前目录不是 git 仓库，因此无法完成“提交 spec commit”这一步。若后续迁入 git 仓库，可再补 commit。
