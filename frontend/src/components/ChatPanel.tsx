"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { formatPrice, formatQuantity } from "@/lib/format";
import type { ChatActions, ChatMessage } from "@/lib/types";

export interface ChatPanelProps {
  messages: ChatMessage[];
  loading: boolean;
  error?: string | null;
  open: boolean;
  onToggle: () => void;
  onSend: (text: string) => void;
}

export default function ChatPanel({ messages, loading, error, open, onToggle, onSend }: ChatPanelProps) {
  const [draft, setDraft] = useState("");
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "end" });
  }, [messages.length, loading, open]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text || loading) return;
    onSend(text);
    setDraft("");
  };

  if (!open) {
    return (
      <aside className="panel h-full w-10 items-center py-2">
        <button
          type="button"
          data-testid="chat-toggle"
          aria-label="Open AI chat"
          onClick={onToggle}
          className="rounded-sm px-1 py-2 text-xs font-semibold text-accent [writing-mode:vertical-rl] hover:bg-terminal-raised"
        >
          AI Assistant ›
        </button>
      </aside>
    );
  }

  return (
    <aside className="panel h-full w-[360px]" data-testid="chat-panel">
      <div className="panel-title">
        <span className="text-accent">FinAlly AI</span>
        <button
          type="button"
          data-testid="chat-toggle"
          aria-label="Collapse AI chat"
          onClick={onToggle}
          className="px-1 text-terminal-muted hover:text-terminal-text"
        >
          ‹ hide
        </button>
      </div>
      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto p-2" data-testid="chat-messages">
        {messages.length === 0 && !loading && (
          <p className="p-2 text-terminal-muted">
            Ask about your portfolio, or tell me to trade — e.g. &ldquo;buy 5 NVDA&rdquo; or &ldquo;add PYPL to my
            watchlist&rdquo;.
          </p>
        )}
        {messages.map((m) => (
          <MessageBubble key={m.id} message={m} />
        ))}
        {loading && (
          <div data-testid="chat-loading" className="flex items-center gap-2 px-2 text-terminal-muted">
            <span className="inline-flex gap-1">
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-accent" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-accent [animation-delay:150ms]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-accent [animation-delay:300ms]" />
            </span>
            Thinking…
          </div>
        )}
        {error && (
          <p data-testid="chat-error" className="px-2 text-xs text-down">
            {error}
          </p>
        )}
        <div ref={endRef} />
      </div>
      <form onSubmit={submit} className="flex gap-1 border-t border-terminal-border p-2">
        <input
          data-testid="chat-input"
          aria-label="Message the AI assistant"
          className="input min-w-0 flex-1 font-sans"
          placeholder="Ask FinAlly…"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
        />
        <button
          data-testid="chat-send"
          type="submit"
          disabled={loading || draft.trim() === ""}
          className="rounded-sm bg-secondary px-3 py-1 text-xs font-semibold text-white hover:brightness-110 disabled:opacity-50"
        >
          Send
        </button>
      </form>
    </aside>
  );
}

function MessageBubble({ message }: { message: ChatMessage }) {
  const isUser = message.role === "user";
  return (
    <div
      data-testid="chat-message"
      data-role={message.role}
      className={`flex flex-col gap-1 ${isUser ? "items-end" : "items-start"}`}
    >
      <div
        className={`max-w-[90%] whitespace-pre-wrap rounded-sm px-2.5 py-1.5 ${
          isUser ? "bg-primary/20 text-terminal-text" : "border border-terminal-border bg-terminal-raised"
        }`}
      >
        {message.content}
      </div>
      {!isUser && <ActionList actions={message.actions} />}
    </div>
  );
}

export function ActionList({ actions }: { actions: ChatActions | null }) {
  const trades = actions?.trades ?? [];
  const changes = actions?.watchlist_changes ?? [];
  if (trades.length === 0 && changes.length === 0) return null;
  return (
    <ul className="w-full max-w-[90%] space-y-0.5 font-mono text-[11px]">
      {trades.map((t, i) => (
        <li
          key={`t-${i}`}
          data-testid="chat-action"
          data-status={t.status}
          className={`rounded-sm border px-2 py-0.5 ${
            t.status === "executed" ? "border-up/40 text-up" : "border-down/40 text-down"
          }`}
        >
          {t.status === "executed" ? "✓" : "✗"} {t.side.toUpperCase()} {formatQuantity(t.quantity)} {t.ticker}
          {t.price != null && t.status === "executed" ? ` @ $${formatPrice(t.price)}` : ""}
          {t.status === "failed" && t.error ? ` — ${t.error}` : ""}
        </li>
      ))}
      {changes.map((c, i) => (
        <li
          key={`w-${i}`}
          data-testid="chat-action"
          data-status={c.status}
          className={`rounded-sm border px-2 py-0.5 ${
            c.status === "executed" ? "border-primary/40 text-primary" : "border-down/40 text-down"
          }`}
        >
          {c.status === "executed" ? "✓" : "✗"} Watchlist {c.action === "add" ? "+" : "−"} {c.ticker}
          {c.status === "failed" && c.error ? ` — ${c.error}` : ""}
        </li>
      ))}
    </ul>
  );
}
