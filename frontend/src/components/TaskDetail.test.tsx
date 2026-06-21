import { render, screen } from "@testing-library/react";
import TaskDetail from "./TaskDetail";
import type { AuditTaskRow } from "../types";

const task: AuditTaskRow = {
  taskName: "a1-dd-financial-reconciliation",
  readinessState: "待复核",
  executionState: "已完成",
  latestVerdict: "人工确认通过",
  latestScore: 8.5,
  qaReportState: "已提供",
  taskRootPath: "/tmp/tasks/a1-dd-financial-reconciliation",
};

it("renders task name, latest verdict, latest score, and task root path", () => {
  render(<TaskDetail task={task} />);

  expect(screen.getByText("a1-dd-financial-reconciliation")).toBeInTheDocument();
  expect(screen.getByText("人工确认通过")).toBeInTheDocument();
  expect(screen.getByText("8.5")).toBeInTheDocument();
  expect(
    screen.getByText("/tmp/tasks/a1-dd-financial-reconciliation"),
  ).toBeInTheDocument();
  expect(screen.getByText("已提供")).toBeInTheDocument();
});
