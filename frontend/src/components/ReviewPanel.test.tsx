import { render, screen } from "@testing-library/react";
import ReviewPanel from "./ReviewPanel";

it("renders review actions and rationale input", () => {
  render(
    <ReviewPanel onAccept={() => {}} onReject={() => {}} onRerun={() => {}} />,
  );

  expect(
    screen.getByRole("button", { name: "接受这次审查" }),
  ).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "标记退回" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "重跑该题" })).toBeInTheDocument();
  expect(screen.getByRole("textbox", { name: "备注" })).toBeInTheDocument();
});
