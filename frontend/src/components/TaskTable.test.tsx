import { render, screen } from "@testing-library/react";
import TaskTable from "./TaskTable";
import type { AuditTaskRow } from "../types";

const rows: AuditTaskRow[] = [
  {
    taskName: "alpha-reconcile",
    readinessState: "missing_refine_test",
    executionState: "idle",
    latestVerdict: "pending",
  },
];

it("renders task name, readiness state, execution state, and verdict", () => {
  render(<TaskTable rows={rows} />);

  expect(screen.getByText("alpha-reconcile")).toBeInTheDocument();
  expect(screen.getByText("缺少 refine_test")).toBeInTheDocument();
  expect(screen.getByText("未开始")).toBeInTheDocument();
  expect(screen.getByText("待生成结论")).toBeInTheDocument();
});
