import type { AuditTaskRow } from "./types";

const READINESS_STATE_LABELS: Record<string, string> = {
  ready: "就绪",
  missing_refine_assets: "缺少 refine 轨迹与测试",
  missing_refine_test: "缺少 refine_test",
  source_conflict: "来源冲突",
};

const EXECUTION_STATE_LABELS: Record<string, string> = {
  idle: "未开始",
  queued: "排队中",
  running: "运行中",
  completed: "已完成",
  cancelled: "已取消",
  idle_timeout: "空闲超时",
  total_timeout: "整体超时",
  process_failure: "执行失败",
  preload_check_failed: "预检查失败",
  task_not_found: "任务不存在",
};

const VERDICT_LABELS: Record<string, string> = {
  pending: "待生成结论",
  approve: "通过",
  approved: "通过",
  pass: "通过",
  passed: "通过",
  reject: "不通过",
  rejected: "不通过",
  fail: "不通过",
  failed: "不通过",
  task_not_found: "任务不存在",
};

const LOG_PREFIX_LABELS: Array<[string, string]> = [
  ["COMMAND:", "命令:"],
  ["TASK_ROOT:", "任务目录:"],
  ["PROMPT:", "审查提示:"],
  ["STATUS:", "执行状态:"],
  ["EXIT_CODE:", "退出码:"],
  ["PROCESS_ERROR:", "进程错误:"],
  ["RAW_RESPONSE:", "原始响应:"],
  ["VERDICT:", "审核结论:"],
  ["SUMMARY:", "审核摘要:"],
  ["CWD:", "工作目录:"],
  ["ARGV:", "命令参数:"],
  ["ENV_TASK_ROOT:", "环境任务目录:"],
  ["STDIN_PROMPT:", "标准输入提示词:"],
  ["ENV_PROMPT:", "环境变量提示词:"],
  ["PROMPT_SOURCE:", "提示词来源:"],
  ["--- STDOUT ---", "--- 标准输出 ---"],
  ["--- STDERR ---", "--- 标准错误 ---"],
];

export function normalizeTaskRow(task: AuditTaskRow): AuditTaskRow {
  return {
    ...task,
    readinessState: localizeReadinessState(task.readinessState),
    executionState: localizeExecutionState(task.executionState),
    latestVerdict: localizeVerdict(task.latestVerdict),
    latestSummary: localizeSummary(task.latestSummary),
    latestLog: localizeLogOutput(task.latestLog),
  };
}

export function normalizeTaskRows(tasks: AuditTaskRow[]): AuditTaskRow[] {
  return tasks.map(normalizeTaskRow);
}

export function formatTaskIdentity(task: AuditTaskRow): string {
  if (typeof task.taskId !== "number") {
    return task.taskName;
  }

  return `${task.taskName} · #${task.taskId}`;
}

export function localizeReadinessState(value: string): string {
  return localizeToken(value, READINESS_STATE_LABELS);
}

export function localizeExecutionState(value: string): string {
  return localizeToken(value, EXECUTION_STATE_LABELS);
}

export function localizeVerdict(value?: string): string {
  if (!value) {
    return "待生成结论";
  }
  return localizePlainText(localizeToken(value, VERDICT_LABELS));
}

export function localizeSummary(value?: string | null): string | null | undefined {
  if (!value) {
    return value;
  }

  return localizePlainText(value).replaceAll(": ", "：");
}

export function localizeLogOutput(
  value?: string | string[] | null,
): string | string[] | null | undefined {
  if (Array.isArray(value)) {
    return value.map(localizeLogLine);
  }

  if (!value) {
    return value;
  }

  return value
    .split("\n")
    .map(localizeLogLine)
    .join("\n");
}

function localizeLogLine(line: string): string {
  const localizedPrefix = LOG_PREFIX_LABELS.find(([prefix]) => line.startsWith(prefix));
  const withPrefix =
    localizedPrefix == null
      ? line
      : `${localizedPrefix[1]}${line.slice(localizedPrefix[0].length)}`;

  return localizePlainText(withPrefix).replaceAll(": ", "：");
}

function localizeToken(value: string, labels: Record<string, string>): string {
  const normalizedValue = value.trim();
  const directLabel = labels[normalizedValue] ?? labels[normalizedValue.toLowerCase()];
  if (directLabel) {
    return directLabel;
  }

  if (normalizedValue.toLowerCase().startsWith("skipped_")) {
    const reason = normalizedValue.slice("skipped_".length);
    return `已跳过（${localizeToken(reason, READINESS_STATE_LABELS)}）`;
  }

  return normalizedValue;
}

function localizePlainText(value: string): string {
  return value
    .replaceAll("[review]", "[复核]")
    .replaceAll("[audit]", "[审查]")
    .replaceAll("rerun requested", "已请求重跑")
    .replaceAll("opened qa_report.md", "已打开 qa_report.md")
    .replaceAll("summary score", "摘要评分")
    .replaceAll("waiting for preload assets before rerun", "等待预加载资源后再重跑")
    .replace(/\bcompleted\b/gi, "已完成")
    .replace(/\bprocess_failure\b/gi, "执行失败")
    .replace(/\bidle_timeout\b/gi, "空闲超时")
    .replace(/\btotal_timeout\b/gi, "整体超时")
    .replace(/\bcancelled\b/gi, "已取消")
    .replace(/\brunning\b/gi, "运行中")
    .replace(/\bqueued\b/gi, "排队中")
    .replace(/\bidle\b/gi, "未开始")
    .replace(/\bpending\b/gi, "待处理")
    .replace(/\bapprove(?:d)?\b/gi, "通过")
    .replace(/\bpass(?:ed)?\b/gi, "通过")
    .replace(/\breject(?:ed)?\b/gi, "不通过")
    .replace(/\bfail(?:ed)?\b/gi, "不通过")
    .replace(/\btask_not_found\b/gi, "任务不存在");
}
