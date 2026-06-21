import { render, screen } from "@testing-library/react";
import App from "./App";

it("renders the audit workbench shell with controls and task table", () => {
  render(<App />);

  expect(
    screen.getByRole("heading", { name: "QA 报告批量审查台", level: 1 }),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "开始审查" }),
  ).toBeInTheDocument();
  expect(screen.getByRole("spinbutton", { name: "并发数" })).toBeInTheDocument();
  expect(screen.getByRole("combobox", { name: "审查通道" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "题包导入" })).toBeInTheDocument();
  expect(screen.getByLabelText("选择 ZIP 题包")).toBeInTheDocument();
  expect(
    screen.getByRole("columnheader", { name: "任务名称" }),
  ).toBeInTheDocument();
});
