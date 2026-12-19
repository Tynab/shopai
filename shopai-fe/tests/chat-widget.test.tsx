import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ChatWidget } from "@/components/chat-widget";
import { jsonResponse } from "./fixtures";

beforeEach(() => {
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockReturnValue({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })
  );
  Element.prototype.scrollTo = vi.fn();
});
afterEach(() => vi.unstubAllGlobals());

function reply(text: string, conversationId = "c1", source = "fallback") {
  return jsonResponse({ conversation_id: conversationId, mode: "with_context", reply: text, used_context: true, source, messages: [] });
}

describe("ChatWidget", () => {
  it("gửi tin và giữ conversation_id cho câu hỏi tiếp theo", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(reply("Gợi ý tai nghe")).mockResolvedValueOnce(reply("Có màu Đen"));
    vi.stubGlobal("fetch", fetchMock);
    render(<ChatWidget />);

    await userEvent.type(screen.getByLabelText("Câu hỏi"), "tai nghe dưới 500k{enter}");
    expect(await screen.findByText("Gợi ý tai nghe")).toBeInTheDocument();
    expect(screen.getByText(/bot dự phòng/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Cái màu đen còn hàng không?" }));
    expect(await screen.findByText("Có màu Đen")).toBeInTheDocument();
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toMatchObject({ conversation_id: "c1", mode: "with_context" });
  });

  it("đổi chế độ thì bắt đầu hội thoại mới", async () => {
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(reply("ok")));
    vi.stubGlobal("fetch", fetchMock);
    render(<ChatWidget />);
    await userEvent.type(screen.getByLabelText("Câu hỏi"), "xin chào{enter}");
    await screen.findByText("ok");

    await userEvent.click(screen.getByRole("button", { name: "Không nhớ" }));
    expect(screen.queryByText("ok")).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Câu hỏi"), "xin chào{enter}");
    await screen.findByText("ok");
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ message: "xin chào", mode: "without_context" });
  });

  it("hiện lỗi dễ đọc", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ detail: "Bạn gửi tin nhắn hơi nhanh" }, 429)));
    render(<ChatWidget />);
    await userEvent.type(screen.getByLabelText("Câu hỏi"), "xin chào{enter}");
    expect(await screen.findByText("Bạn gửi tin nhắn hơi nhanh")).toBeInTheDocument();
  });

  it("đóng sẵn trên màn hình nhỏ", () => {
    vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches: false }));
    render(<ChatWidget />);
    expect(screen.getByRole("button", { name: "Mở chat hỗ trợ" })).toBeInTheDocument();
  });
});
