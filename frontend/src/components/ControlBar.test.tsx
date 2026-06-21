import { fireEvent, render, screen } from "@testing-library/react";
import { jest } from "@jest/globals";
import ControlBar from "./ControlBar";

it("renders the start review action and concurrency input", () => {
  render(
    <ControlBar
      concurrency={2}
      isLoading={false}
      onConcurrencyChange={() => {}}
      onProviderChange={() => {}}
      selectedProvider="openai"
    />,
  );

  expect(
    screen.getByRole("button", { name: "开始审查" }),
  ).toBeInTheDocument();
  expect(screen.getByRole("spinbutton", { name: "并发数" })).toHaveValue(2);
});

it("shows provider readiness and lets the user select the active provider", () => {
  const handleProviderChange = jest.fn();

  render(
    <ControlBar
      concurrency={1}
      isLoading={false}
      onConcurrencyChange={() => {}}
      onProviderChange={handleProviderChange}
      providerConfig={{
        currentProvider: "openai",
        providers: {
          cli: { configured: true, missing: [] },
          openai: { configured: true, missing: [] },
          claude: { configured: false, missing: ["ANTHROPIC_API_KEY"] },
          deepseek: { configured: false, missing: ["DEEPSEEK_API_KEY"] },
        },
      }}
      selectedProvider="openai"
    />,
  );

  expect(screen.getByText("当前审查通道：openai")).toBeInTheDocument();
  expect(screen.getByRole("combobox", { name: "审查通道" })).toHaveValue("openai");
  expect(screen.getByText("cli：已就绪")).toBeInTheDocument();
  expect(screen.getByText("claude：缺少 ANTHROPIC_API_KEY")).toBeInTheDocument();

  fireEvent.change(screen.getByRole("combobox", { name: "审查通道" }), {
    target: { value: "cli" },
  });

  expect(handleProviderChange).toHaveBeenCalledWith("cli");
});
