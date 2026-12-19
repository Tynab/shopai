import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import HomePage from "@/app/page";
import { jsonResponse, makeProduct } from "./fixtures";

const products = [makeProduct(), makeProduct({ id: "p002", name: "Bàn phím cơ KPro Mini", slug: "ban-phim", price: 790000 })];

beforeEach(() => {
  vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches: false }));
  Element.prototype.scrollTo = vi.fn();
});
afterEach(() => vi.unstubAllGlobals());

function lastUrl(fetchMock: ReturnType<typeof vi.fn>) {
  return String(fetchMock.mock.calls.at(-1)?.[0]);
}

describe("HomePage", () => {
  it("tải sản phẩm, lọc theo chip và thêm vào giỏ", async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(jsonResponse({ products, categories: ["Tất cả", "Điện tử"] }))
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<HomePage />);

    expect(await screen.findByText("Bàn phím cơ KPro Mini")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Tai nghe dưới 500k" }));
    await waitFor(() => expect(lastUrl(fetchMock)).toContain("search=tai+nghe&max_price=500000"));

    await userEvent.selectOptions(screen.getByRole("combobox"), "price_desc");
    await waitFor(() => expect(lastUrl(fetchMock)).toContain("sort=price_desc"));

    await userEvent.click(screen.getAllByRole("button", { name: "Thêm vào giỏ" })[0]);
    expect(screen.getByRole("button", { name: /Mở giỏ hàng \(1 sản phẩm\)/ })).toBeInTheDocument();
    expect(JSON.parse(window.localStorage.getItem("shopai.cart.v1") || "[]")).toHaveLength(1);
  });

  it("hiện lỗi và cho thử lại", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ detail: "Cơ sở dữ liệu tạm thời không phản hồi" }, 503))
      .mockImplementation(() => Promise.resolve(jsonResponse({ products, categories: ["Tất cả"] })));
    vi.stubGlobal("fetch", fetchMock);
    render(<HomePage />);

    expect(await screen.findByText("Cơ sở dữ liệu tạm thời không phản hồi")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("Bàn phím cơ KPro Mini")).toBeInTheDocument();
  });

  it("báo khi không có sản phẩm phù hợp", async () => {
    vi.stubGlobal("fetch", vi.fn().mockImplementation(() => Promise.resolve(jsonResponse({ products: [], categories: ["Tất cả"] }))));
    render(<HomePage />);
    expect(await screen.findByText(/Không có sản phẩm phù hợp/)).toBeInTheDocument();
  });
});
