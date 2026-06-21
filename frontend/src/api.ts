import type {
  AuditProvider,
  AuditStartBatch,
  AuditTaskList,
  ImportBatch,
  ProviderConfig,
  QueueConfig,
  ReviewDecision,
  ReviewDecisionRecord,
} from "./types";

export async function fetchQueueConfig(): Promise<QueueConfig> {
  const response = await fetch("/api/audits/queue-config");

  if (!response.ok) {
    throw new Error(`获取队列配置失败：${response.status}`);
  }

  return (await response.json()) as QueueConfig;
}

export async function fetchProviderConfig(): Promise<ProviderConfig> {
  const response = await fetch("/api/audits/provider-config");

  if (!response.ok) {
    throw new Error(`获取审查通道配置失败：${response.status}`);
  }

  return (await response.json()) as ProviderConfig;
}

export async function fetchAuditTasks(): Promise<AuditTaskList> {
  const response = await fetch("/api/audits/tasks");

  if (!response.ok) {
    throw new Error(`获取审查任务失败：${response.status}`);
  }

  return (await response.json()) as AuditTaskList;
}

export async function startAuditBatch(
  taskIds: number[],
  provider: AuditProvider,
): Promise<AuditStartBatch> {
  const response = await fetch("/api/audits/start", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      taskIds,
      provider,
    }),
  });

  if (!response.ok) {
    throw new Error(`启动批量审查失败：${response.status}`);
  }

  return (await response.json()) as AuditStartBatch;
}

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

export async function submitReviewDecision(
  runId: number,
  decision: ReviewDecision,
  rationale: string,
): Promise<ReviewDecisionRecord> {
  const response = await fetch(`/api/runs/${runId}/review`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      decision,
      rationale: rationale.trim() || null,
    }),
  });

  if (!response.ok) {
    throw new Error(`提交复核结论失败：${response.status}`);
  }

  return (await response.json()) as ReviewDecisionRecord;
}
