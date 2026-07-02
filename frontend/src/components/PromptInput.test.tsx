import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { PromptInput } from "./PromptInput";

describe("PromptInput", () => {
  it("calls onChange when typing into the textarea", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<PromptInput value="" onChange={onChange} />);

    const textarea = screen.getByPlaceholderText("Describe the app you want to build...");
    await user.type(textarea, "a");

    expect(onChange).toHaveBeenCalled();
  });

  it("calls onSubmit when the submit button is clicked", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<PromptInput value="a prompt" onChange={vi.fn()} onSubmit={onSubmit} />);

    await user.click(screen.getByRole("button", { name: "Submit" }));

    expect(onSubmit).toHaveBeenCalledTimes(1);
  });

  it("does not render a submit button when onSubmit is not provided", () => {
    render(<PromptInput value="" onChange={vi.fn()} />);
    expect(screen.queryByRole("button", { name: "Submit" })).not.toBeInTheDocument();
  });
});
