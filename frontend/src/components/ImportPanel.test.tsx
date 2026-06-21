import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { jest } from "@jest/globals";

import type { ImportedTaskRecord } from "../types";

const importZipArchivesMock = jest.fn();

jest.unstable_mockModule("../api", () => ({
  importZipArchives: importZipArchivesMock,
}));

const { default: ImportPanel } = await import("./ImportPanel");

const importedItems: ImportedTaskRecord[] = [
  {
    taskImport: {
      id: 1,
      zipName: "finance-a.zip",
      zipPath: "/tmp/imports/finance-a.zip",
      extractionPath: "/tmp/tasks/1/workspace",
      taskRootPath: "/tmp/tasks/1/workspace/finance-a",
    },
    auditTask: {
      id: 11,
      taskImportId: 1,
      taskName: "finance-a",
      qaReportPresent: true,
      readinessState: "待预加载",
      executionState: "未开始",
    },
  },
];

describe("ImportPanel", () => {
  beforeEach(() => {
    importZipArchivesMock.mockReset();
  });

  afterEach(() => {
    jest.restoreAllMocks();
  });

  it("disables the import button before files are selected", () => {
    render(<ImportPanel onImported={jest.fn()} />);

    expect(screen.getByRole("button", { name: "开始导入" })).toBeDisabled();
    expect(
      screen.getByText("可一次选择多个 ZIP 题包，导入后会自动刷新任务列表。"),
    ).toBeInTheDocument();
  });

  it("shows the selected zip count and file names", () => {
    render(<ImportPanel onImported={jest.fn()} />);

    const input = screen.getByLabelText("选择 ZIP 题包");
    const fileA = new File(["a"], "finance-a.zip", { type: "application/zip" });
    const fileB = new File(["b"], "finance-b.zip", { type: "application/zip" });

    fireEvent.change(input, { target: { files: [fileA, fileB] } });

    expect(screen.getByText("已选择 2 个 ZIP 题包")).toBeInTheDocument();
    expect(screen.getByText("finance-a.zip")).toBeInTheDocument();
    expect(screen.getByText("finance-b.zip")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "开始导入" })).toBeEnabled();
  });

  it("translates invalid zip archive into Chinese error text and keeps files selected", async () => {
    importZipArchivesMock.mockRejectedValue(new Error("invalid zip archive"));

    render(<ImportPanel onImported={jest.fn()} />);

    const input = screen.getByLabelText("选择 ZIP 题包");
    const file = new File(["broken"], "broken.zip", { type: "application/zip" });

    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "开始导入" }));

    await waitFor(() =>
      expect(screen.getByText("导入失败：ZIP 压缩包无效，请确认题包文件完整后重试。")).toBeInTheDocument(),
    );
    expect(screen.getByText("broken.zip")).toBeInTheDocument();
  });

  it("calls onImported and clears selected files after a successful import", async () => {
    const handleImported = jest.fn();
    importZipArchivesMock.mockResolvedValue({ items: importedItems });

    render(<ImportPanel onImported={handleImported} />);

    const input = screen.getByLabelText("选择 ZIP 题包") as HTMLInputElement;
    const file = new File(["ok"], "finance-a.zip", { type: "application/zip" });

    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "开始导入" }));

    await waitFor(() => expect(importZipArchivesMock).toHaveBeenCalledWith([file]));
    await waitFor(() => expect(handleImported).toHaveBeenCalledWith(importedItems));
    await waitFor(() =>
      expect(screen.getByText("已选择 0 个 ZIP 题包")).toBeInTheDocument(),
    );
    expect(input.value).toBe("");
  });

  it("disables the file input and import button while importing and avoids duplicate submits", async () => {
    let resolveImport: ((value: { items: ImportedTaskRecord[] }) => void) | undefined;
    importZipArchivesMock.mockImplementation(
      () =>
        new Promise<{ items: ImportedTaskRecord[] }>((resolve) => {
          resolveImport = resolve;
        }),
    );

    render(<ImportPanel onImported={jest.fn()} />);

    const input = screen.getByLabelText("选择 ZIP 题包") as HTMLInputElement;
    const button = screen.getByRole("button", { name: "开始导入" });
    const file = new File(["ok"], "finance-a.zip", { type: "application/zip" });

    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(button);

    expect(input.disabled).toBe(true);
    expect(screen.getByRole("button", { name: "导入中..." })).toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: "导入中..." }));
    expect(importZipArchivesMock).toHaveBeenCalledTimes(1);

    resolveImport?.({ items: importedItems });

    await waitFor(() =>
      expect(screen.getByRole("button", { name: "开始导入" })).toBeDisabled(),
    );
  });

  it("clears files and shows a refresh warning when import succeeds but onImported fails", async () => {
    const handleImported = jest.fn().mockRejectedValue(new Error("refresh failed"));
    importZipArchivesMock.mockResolvedValue({ items: importedItems });

    render(<ImportPanel onImported={handleImported} />);

    const input = screen.getByLabelText("选择 ZIP 题包") as HTMLInputElement;
    const file = new File(["ok"], "finance-a.zip", { type: "application/zip" });

    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "开始导入" }));

    await waitFor(() => expect(handleImported).toHaveBeenCalledWith(importedItems));
    await waitFor(() =>
      expect(
        screen.getByText("题包已导入，但后续刷新失败，请稍后刷新页面查看最新任务列表。"),
      ).toBeInTheDocument(),
    );
    expect(screen.getByText("已选择 0 个 ZIP 题包")).toBeInTheDocument();
    expect(screen.queryByText("finance-a.zip")).not.toBeInTheDocument();
    expect(input.value).toBe("");
  });

  it("shows a Chinese fallback message for unknown import errors", async () => {
    importZipArchivesMock.mockRejectedValue(new Error("server exploded"));

    render(<ImportPanel onImported={jest.fn()} />);

    const input = screen.getByLabelText("选择 ZIP 题包");
    const file = new File(["broken"], "broken.zip", { type: "application/zip" });

    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "开始导入" }));

    await waitFor(() =>
      expect(screen.getByText("导入失败：请稍后重试，或刷新页面后再次导入。")).toBeInTheDocument(),
    );
    expect(screen.queryByText("server exploded")).not.toBeInTheDocument();
  });
});
