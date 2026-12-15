import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import ChatPanel from "./ChatPanel";
import { chatMessage } from "@/test/fixtures";

const base = { loading: false, open: true, onToggle: vi.fn(), onSend: vi.fn() };

describe("ChatPanel", () => {
  it("renders the conversation with inline trade and watchlist actions", () => {
    const messages = [
      chatMessage({ role: "user", content: "buy 1 AAPL and watch PYPL" }),
      chatMessage({
        role: "assistant",
        content: "Done.",
        actions: {
          trades: [
            { ticker: "AAPL", side: "buy", quantity: 1, status: "executed", price: 190.5 },
            { ticker: "TSLA", side: "buy", quantity: 999, status: "failed", error: "Insufficient cash" },
          ],
          watchlist_changes: [{ ticker: "PYPL", action: "add", status: "executed" }],
        },
      }),
    ];
    render(<ChatPanel {...base} messages={messages} />);
    const bubbles = screen.getAllByTestId("chat-message");
    expect(bubbles).toHaveLength(2);
    expect(bubbles[0]).toHaveAttribute("data-role", "user");
    expect(bubbles[1]).toHaveTextContent("Done.");

    const actions = screen.getAllByTestId("chat-action");
    expect(actions).toHaveLength(3);
    expect(actions[0]).toHaveAttribute("data-status", "executed");
    expect(actions[0]).toHaveTextContent("BUY 1 AAPL @ $190.50");
    expect(actions[1]).toHaveAttribute("data-status", "failed");
    expect(actions[1]).toHaveTextContent("Insufficient cash");
    expect(actions[2]).toHaveTextContent("Watchlist + PYPL");
  });

  it("shows a loading indicator and disables send while waiting", () => {
    render(<ChatPanel {...base} loading messages={[]} />);
    expect(screen.getByTestId("chat-loading")).toBeInTheDocument();
    expect(screen.getByTestId("chat-send")).toBeDisabled();
  });

  it("sends trimmed text and clears the input", async () => {
    const onSend = vi.fn();
    render(<ChatPanel {...base} onSend={onSend} messages={[]} />);
    await userEvent.type(screen.getByTestId("chat-input"), "  how am I doing?  ");
    await userEvent.click(screen.getByTestId("chat-send"));
    expect(onSend).toHaveBeenCalledWith("how am I doing?");
    expect(screen.getByTestId("chat-input")).toHaveValue("");
  });

  it("collapses to a toggle", async () => {
    const onToggle = vi.fn();
    render(<ChatPanel {...base} open={false} onToggle={onToggle} messages={[]} />);
    expect(screen.queryByTestId("chat-input")).toBeNull();
    await userEvent.click(screen.getByTestId("chat-toggle"));
    expect(onToggle).toHaveBeenCalled();
  });

  it("shows request errors", () => {
    render(<ChatPanel {...base} error="Cannot reach the server" messages={[]} />);
    expect(screen.getByTestId("chat-error")).toHaveTextContent("Cannot reach the server");
  });
});
