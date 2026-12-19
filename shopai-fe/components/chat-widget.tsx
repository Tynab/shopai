"use client";

import { Bot, MessageCircle, Send, X } from "lucide-react";
import { FormEvent, useEffect, useRef, useState } from "react";
import { errorText, sendChatMessage } from "@/lib/api";
import type { ChatMessage, ChatMode } from "@/lib/types";

export const STARTER_PROMPTS = [
  "Tôi muốn mua tai nghe dưới 500k",
  "Cái màu đen còn hàng không?",
  "Kiểm tra đơn OD1001",
  "Chính sách đổi trả thế nào?"
];

const MAX_MESSAGE_LENGTH = 1000;

const GREETINGS: Record<ChatMode, string> = {
  with_context:
    "Chào bạn, mình có thể tư vấn sản phẩm, tra đơn hàng và hỗ trợ chính sách của ShopAI. Mình đang nhớ ngữ cảnh, bạn có thể hỏi nối tiếp như 'cái đó' hoặc 'màu đen'.",
  without_context: "Mình đang ở chế độ không nhớ ngữ cảnh. Mỗi câu hỏi sẽ được xử lý độc lập."
};

type DisplayMessage = ChatMessage & { error?: boolean };

export function ChatWidget() {
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<ChatMode>("with_context");
  const [conversationId, setConversationId] = useState<string>();
  const [messages, setMessages] = useState<DisplayMessage[]>([{ role: "assistant", content: GREETINGS.with_context }]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [usingFallback, setUsingFallback] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const launcherRef = useRef<HTMLButtonElement>(null);
  // Chỉ đưa focus khi người dùng tự mở/đóng, không phải khi tự mở lúc tải trang.
  const focusOnToggle = useRef(false);
  // Bỏ qua câu trả lời đến muộn sau khi người dùng đã đổi chế độ.
  const sessionRef = useRef(0);

  // Mở sẵn trên màn hình rộng; trên điện thoại khung chat sẽ che hết trang nên để người dùng tự mở.
  useEffect(() => {
    if (window.matchMedia("(min-width: 1024px)").matches) setOpen(true);
  }, []);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, loading, open]);

  useEffect(() => {
    if (!focusOnToggle.current) return;
    focusOnToggle.current = false;
    if (open) inputRef.current?.focus();
    else launcherRef.current?.focus();
  }, [open]);

  function toggle(next: boolean) {
    focusOnToggle.current = true;
    setOpen(next);
  }

  async function submitMessage(message: string) {
    const trimmed = message.trim();
    if (!trimmed || loading) return;

    const session = sessionRef.current;
    // Trên điện thoại, focus lại ô nhập sau khi bấm câu gợi ý sẽ bật bàn phím ảo không cần thiết.
    const refocus = document.activeElement === inputRef.current;
    setMessages((current) => [...current, { role: "user", content: trimmed }]);
    setInput("");
    setLoading(true);

    try {
      const response = await sendChatMessage({ message: trimmed, mode, conversation_id: conversationId });
      if (session !== sessionRef.current) return;
      setConversationId(response.conversation_id);
      setUsingFallback(response.source === "fallback");
      setMessages((current) => [...current, { role: "assistant", content: response.reply }]);
    } catch (error) {
      if (session !== sessionRef.current) return;
      setMessages((current) => [
        ...current,
        { role: "assistant", content: errorText(error, "Không gửi được tin nhắn, thử lại nhé."), error: true }
      ]);
    } finally {
      if (session === sessionRef.current) {
        setLoading(false);
        if (refocus) inputRef.current?.focus();
      }
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submitMessage(input);
  }

  function switchMode(nextMode: ChatMode) {
    if (nextMode === mode) return;
    sessionRef.current += 1;
    setMode(nextMode);
    setConversationId(undefined);
    setLoading(false);
    setUsingFallback(false);
    setMessages([{ role: "assistant", content: GREETINGS[nextMode] }]);
  }

  if (!open) {
    return (
      <button
        ref={launcherRef}
        type="button"
        className="fixed bottom-5 right-5 z-30 inline-flex h-14 w-14 items-center justify-center rounded-full bg-brand-orange text-white shadow-panel transition hover:bg-brand-orange-dark"
        onClick={() => toggle(true)}
        aria-label="Mở chat hỗ trợ"
      >
        <MessageCircle className="h-6 w-6" />
      </button>
    );
  }

  return (
    <section
      aria-label="Chat hỗ trợ khách hàng"
      onKeyDown={(event) => {
        if (event.key === "Escape") toggle(false);
      }}
      className="fixed bottom-4 right-4 z-30 flex h-[min(620px,calc(100dvh-32px))] w-[min(392px,calc(100vw-32px))] flex-col overflow-hidden rounded-lg border border-slate-200 bg-white shadow-panel"
    >
      <header className="flex h-16 shrink-0 items-center justify-between border-b border-slate-200 bg-brand-ink px-4 text-white">
        <div className="flex min-w-0 items-center gap-3">
          <div className="grid h-9 w-9 place-items-center rounded-md bg-white/10">
            <Bot className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <h2 className="truncate text-sm font-bold">ShopAI CSKH</h2>
            <p className="truncate text-xs text-slate-300">
              {mode === "with_context" ? "Nhớ ngữ cảnh" : "Không nhớ ngữ cảnh"}
              {usingFallback ? " · bot dự phòng" : ""}
            </p>
          </div>
        </div>
        <button
          type="button"
          className="rounded-md p-2 text-slate-300 hover:bg-white/10 hover:text-white"
          onClick={() => toggle(false)}
          aria-label="Đóng chat"
        >
          <X className="h-5 w-5" />
        </button>
      </header>

      <div className="grid shrink-0 grid-cols-2 gap-2 border-b border-slate-200 p-3" role="group" aria-label="Chế độ chat">
        {(["with_context", "without_context"] as const).map((item) => (
          <button
            type="button"
            key={item}
            aria-pressed={mode === item}
            className={`h-9 rounded-md text-sm font-semibold ${
              mode === item ? "bg-brand-orange text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"
            }`}
            onClick={() => switchMode(item)}
          >
            {item === "with_context" ? "Nhớ ngữ cảnh" : "Không nhớ"}
          </button>
        ))}
      </div>

      <div
        ref={listRef}
        className="scrollbar-thin flex-1 space-y-3 overflow-y-auto bg-slate-50 px-4 py-4"
        role="log"
        aria-live="polite"
      >
        {messages.map((message, index) => (
          <div key={`${message.role}-${index}`} className={`flex ${message.role === "user" ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-[82%] whitespace-pre-line break-words rounded-lg px-3 py-2 text-sm leading-6 ${
                message.role === "user"
                  ? "bg-brand-orange text-white"
                  : message.error
                    ? "border border-rose-200 bg-rose-50 text-rose-700"
                    : "border border-slate-200 bg-white text-slate-800"
              }`}
            >
              {message.content}
            </div>
          </div>
        ))}
        {loading ? (
          <div className="flex justify-start">
            <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-500">Đang trả lời...</div>
          </div>
        ) : null}
      </div>

      <div className="shrink-0 border-t border-slate-200 bg-white p-3">
        <div className="mb-3 flex gap-2 overflow-x-auto">
          {STARTER_PROMPTS.map((prompt) => (
            <button
              type="button"
              key={prompt}
              className="h-8 shrink-0 rounded-md border border-slate-200 px-3 text-xs font-medium text-slate-600 hover:border-brand-orange hover:text-brand-orange disabled:opacity-50"
              onClick={() => void submitMessage(prompt)}
              disabled={loading}
            >
              {prompt}
            </button>
          ))}
        </div>
        <form className="flex gap-2" onSubmit={handleSubmit}>
          <label className="sr-only" htmlFor="chat-input">
            Câu hỏi
          </label>
          <input
            id="chat-input"
            ref={inputRef}
            className="h-11 min-w-0 flex-1 rounded-md border border-slate-200 px-3 text-base outline-none focus:border-brand-orange sm:text-sm"
            value={input}
            maxLength={MAX_MESSAGE_LENGTH}
            onChange={(event) => setInput(event.target.value)}
            placeholder="Nhập câu hỏi..."
            autoComplete="off"
          />
          <button
            type="submit"
            className="grid h-11 w-11 place-items-center rounded-md bg-brand-ink text-white hover:bg-slate-700 disabled:bg-slate-300"
            disabled={loading || !input.trim()}
            aria-label="Gửi"
          >
            <Send className="h-4 w-4" />
          </button>
        </form>
      </div>
    </section>
  );
}
