import { useRef, useState } from "react";
import type { Dispatch, RefObject, SetStateAction } from "react";

import { importZipArchives } from "../api";
import type { ImportedTaskRecord } from "../types";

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

const errorMessageMap: Record<string, string> = {
  "invalid zip archive": "导入失败：ZIP 压缩包无效，请确认题包文件完整后重试。",
  "multiple task roots detected": "导入失败：题包内检测到多个任务根目录，请保留单个任务后重试。",
  "no task root detected": "导入失败：未检测到任务根目录，请检查题包结构后重试。",
  "zip contains unsafe paths": "导入失败：题包包含不安全路径，请重新打包后重试。",
};

const importFallbackMessage = "导入失败：请稍后重试，或刷新页面后再次导入。";
const refreshFallbackMessage = "题包已导入，但后续刷新失败，请稍后刷新页面查看最新任务列表。";

function getErrorMessage(error: unknown): string {
  if (error instanceof Error) {
    return errorMessageMap[error.message] ?? importFallbackMessage;
  }

  return importFallbackMessage;
}

function clearSelectedFiles(
  setSelectedFiles: Dispatch<SetStateAction<File[]>>,
  inputRef: RefObject<HTMLInputElement | null>,
) {
  setSelectedFiles([]);

  if (inputRef.current) {
    inputRef.current.value = "";
  }
}

export default function ImportPanel({ onImported }: ImportPanelProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [isImporting, setIsImporting] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  async function handleImport() {
    if (selectedFiles.length === 0 || isImporting) {
      return;
    }

    setErrorMessage("");
    setIsImporting(true);

    try {
      const result = await importZipArchives(selectedFiles);
      clearSelectedFiles(setSelectedFiles, inputRef);

      try {
        await onImported(result.items);
      } catch {
        setErrorMessage(refreshFallbackMessage);
      }
    } catch (error) {
      setErrorMessage(getErrorMessage(error));
    } finally {
      setIsImporting(false);
    }
  }

  return (
    <section aria-label="题包导入面板" style={panelStyle}>
      <div style={{ marginBottom: "16px" }}>
        <h2
          style={{
            color: "#0f172a",
            fontSize: "1.1rem",
            margin: 0,
          }}
        >
          题包导入
        </h2>
        <p
          style={{
            color: "#475569",
            lineHeight: 1.6,
            margin: "6px 0 0",
          }}
        >
          可一次选择多个 ZIP 题包，导入后会自动刷新任务列表。
        </p>
      </div>

      <div
        style={{
          alignItems: "end",
          display: "flex",
          flexWrap: "wrap",
          gap: "16px",
        }}
      >
        <label
          htmlFor="import-zip-archives"
          style={{
            color: "#1e293b",
            display: "grid",
            fontWeight: 600,
            gap: "8px",
          }}
        >
          选择 ZIP 题包
          <input
            ref={inputRef}
            accept=".zip,application/zip"
            disabled={isImporting}
            id="import-zip-archives"
            multiple
            onChange={(event) => {
              const files = Array.from(event.target.files ?? []);
              setSelectedFiles(files);
              setErrorMessage("");
            }}
            style={{
              background: "#ffffff",
              border: "1px solid #cbd5e1",
              borderRadius: "12px",
              color: "#0f172a",
              font: "inherit",
              padding: "10px 12px",
            }}
            type="file"
          />
        </label>

        <button
          disabled={selectedFiles.length === 0 || isImporting}
          onClick={handleImport}
          style={{
            background: selectedFiles.length === 0 || isImporting ? "#94a3b8" : "#2563eb",
            border: 0,
            borderRadius: "999px",
            color: "#ffffff",
            cursor: selectedFiles.length === 0 || isImporting ? "not-allowed" : "pointer",
            fontSize: "0.95rem",
            fontWeight: 700,
            padding: "12px 22px",
          }}
          type="button"
        >
          {isImporting ? "导入中..." : "开始导入"}
        </button>
      </div>

      <div
        style={{
          background: "#eff6ff",
          borderRadius: "14px",
          marginTop: "18px",
          padding: "14px 16px",
        }}
      >
        <p
          style={{
            color: "#0f172a",
            fontSize: "0.95rem",
            fontWeight: 700,
            margin: 0,
          }}
        >
          已选择 {selectedFiles.length} 个 ZIP 题包
        </p>

        {selectedFiles.length > 0 ? (
          <ul
            style={{
              color: "#334155",
              margin: "10px 0 0",
              paddingLeft: "20px",
            }}
          >
            {selectedFiles.map((file) => (
              <li key={`${file.name}-${file.lastModified}`}>{file.name}</li>
            ))}
          </ul>
        ) : (
          <p
            style={{
              color: "#64748b",
              margin: "10px 0 0",
            }}
          >
            请选择一个或多个 ZIP 题包后再开始导入。
          </p>
        )}
      </div>

      {errorMessage ? (
        <p
          role="alert"
          style={{
            color: "#b91c1c",
            fontWeight: 600,
            margin: "16px 0 0",
          }}
        >
          {errorMessage}
        </p>
      ) : null}
    </section>
  );
}
