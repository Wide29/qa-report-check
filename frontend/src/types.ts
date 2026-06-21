export type AuditTaskRow = {
  taskId?: number;
  taskName: string;
  readinessState: string;
  executionState: string;
  latestVerdict?: string;
  latestScore?: number | null;
  latestSummary?: string | null;
  latestProvider?: string | null;
  latestModel?: string | null;
  latestReviewDecision?: string | null;
  qaReportState?: string;
  taskRootPath?: string;
  latestRunId?: number | null;
  latestLog?: string | string[] | null;
  latestReviewRationale?: string | null;
};

export type QueueConfig = {
  max_workers: number;
  pending_count: number;
  active_count: number;
  submitted_count: number;
};

export type AuditProvider = "cli" | "openai" | "claude" | "deepseek";

export type ProviderConfigState = {
  configured: boolean;
  missing: string[];
  model?: string;
  baseUrl?: string;
};

export type ProviderConfig = {
  currentProvider: AuditProvider;
  providers: Record<AuditProvider, ProviderConfigState>;
};

export type AuditStartBatch = {
  items: Array<{
    taskId: number;
    runId: number | null;
    status: string;
    executionState: string;
  }>;
};

export type AuditTaskList = {
  items: AuditTaskRow[];
};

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

export type ReviewDecision = "人工确认通过" | "人工确认退回";

export type ReviewDecisionRecord = {
  id: number;
  auditRunId: number;
  decision: ReviewDecision;
  rationale: string | null;
  createdAt: string;
};
