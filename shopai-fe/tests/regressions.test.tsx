// Test cho các lỗi tìm thấy khi review: mỗi test từng thất bại trên bản trước khi sửa.
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import HomePage from "@/app/page";
import { CartDrawer } from "@/components/cart-drawer";
import { ChatWidget } from "@/components/chat-widget";
import { ApiError, createOrder, getProducts } from "@/lib/api";
import { loadCart, removeOrdered } from "@/lib/cart";
import { jsonResponse, makeProduct } from "./fixtures";

const products = [makeProduct(), makeProduct({ id: "p002", name: "Bàn phím cơ KPro Mini", slug: "ban-phim", price: 790000 })];

function productsFetch() {
  return vi.fn().mockImplementation(() => Promise.resolve(jsonResponse({ products, categories: ["Tất cả"] })));
}

beforeEach(() => {
  vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches: false }));
  Element.prototype.scrollTo = vi.fn();
});
afterEach(() => vi.unstubAllGlobals());

async function fillCheckout() {
  await userEvent.type(screen.getByLabelText("Họ tên"), "Nguyễn An");
  await userEvent.type(screen.getByLabelText("Số điện thoại"), "0901234567");
  await userEvent.type(screen.getByLabelText("Địa chỉ"), "12 Lê Lợi, Đà Nẵng");
}

describe("api", () => {
  it("chạy được trên trình duyệt chưa có AbortSignal.any (Safari < 17.4)", async () => {
    const original = AbortSignal.any;
    // @ts-expect-error giả lập trình duyệt cũ
    delete AbortSignal.any;
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ products: [], categories: [] })));
    try {
      await expect(getProducts({}, new AbortController().signal)).resolves.toEqual({ products: [], categories: [] });
    } finally {
      AbortSignal.any = original;
    }
  });

  it("vẫn hủy được request khi người gọi abort", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(
        (_url: string, init: RequestInit) =>
          new Promise((_resolve, reject) => init.signal?.addEventListener("abort", () => reject(new DOMException("x", "AbortError"))))
      )
    );
    const controller = new AbortController();
    const pending = getProducts({}, controller.signal);
    controller.abort();
    await expect(pending).rejects.toThrow();
  });

  it("body 200 không phải JSON thành ApiError dễ đọc", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>proxy</html>", { status: 200 })));
    const error = await getProducts({}).catch((caught) => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.message).toBe("Máy chủ trả về dữ liệu không hợp lệ.");
  });

  it("gửi Idempotency-Key khi tạo đơn", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ id: "OD1004" }, 201));
    vi.stubGlobal("fetch", fetchMock);
    await createOrder({ customer_name: "A", phone: "0901234567", address: "x", items: [] }, "key-123456");
    expect(fetchMock.mock.calls[0][1].headers).toMatchObject({ "Idempotency-Key": "key-123456" });
  });
});

describe("cart storage", () => {
  it("bỏ mục hỏng thay vì làm sập trang", () => {
    window.localStorage.setItem(
      "shopai.cart.v1",
      JSON.stringify([
        { quantity: 1, product: { id: "p001", price: 1, stock: 5, image_url: "x", name: { x: 1 } } },
        { quantity: 1, product: { id: "p009", price: -5, stock: 5, image_url: "x", name: "âm" } },
        { quantity: 1000.5, product: { id: "p002", price: 790000, stock: 4, image_url: "x", name: "Bàn phím" } },
        { quantity: 2, product: { id: "p002", price: 790000, stock: 4, image_url: "x", name: "trùng" } }
      ])
    );
    const items = loadCart();
    expect(items).toHaveLength(1);
    expect(items[0]).toMatchObject({ quantity: 4, product: { id: "p002", name: "Bàn phím", variants: [] } });

    vi.stubGlobal("fetch", vi.fn().mockReturnValue(new Promise(() => {})));
    expect(() => render(<HomePage />)).not.toThrow();
  });

  it("đặt xong chỉ bớt đúng số đã đặt, giữ sản phẩm thêm sau", () => {
    const items = [
      { product: makeProduct(), quantity: 3 },
      { product: makeProduct({ id: "p002" }), quantity: 1 }
    ];
    expect(removeOrdered(items, [{ product_id: "p001", quantity: 2 }])).toEqual([
      { product: makeProduct(), quantity: 1 },
      { product: makeProduct({ id: "p002" }), quantity: 1 }
    ]);
  });

  it("đồng bộ giỏ khi tab khác thay đổi", async () => {
    vi.stubGlobal("fetch", productsFetch());
    render(<HomePage />);
    await screen.findByText("Bàn phím cơ KPro Mini");
    window.localStorage.setItem("shopai.cart.v1", JSON.stringify([{ product: makeProduct(), quantity: 2 }]));
    act(() => {
      window.dispatchEvent(new StorageEvent("storage", { key: "shopai.cart.v1" }));
    });
    expect(screen.getByRole("button", { name: /Mở giỏ hàng \(2 sản phẩm\)/ })).toBeInTheDocument();
  });
});

describe("page", () => {
  it("chip lọc gửi đúng một request với đủ bộ lọc", async () => {
    const fetchMock = productsFetch();
    vi.stubGlobal("fetch", fetchMock);
    render(<HomePage />);
    await screen.findByText("Bàn phím cơ KPro Mini");
    const before = fetchMock.mock.calls.length;
    await userEvent.click(screen.getByRole("button", { name: "Tai nghe dưới 500k" }));
    await waitFor(() => expect(fetchMock.mock.calls.length).toBeGreaterThan(before));
    await new Promise((resolve) => setTimeout(resolve, 400));
    const urls = fetchMock.mock.calls.slice(before).map((call) => String(call[0]));
    expect(urls).toEqual([expect.stringMatching(/\?search=tai\+nghe&max_price=500000$/)]);
  });

  it("giỏ hàng nhận focus, giữ Tab bên trong và trả focus khi đóng", async () => {
    vi.stubGlobal("fetch", productsFetch());
    render(<HomePage />);
    await screen.findByText("Bàn phím cơ KPro Mini");
    const addButton = screen.getAllByRole("button", { name: "Thêm vào giỏ" })[0];
    await userEvent.click(addButton);
    const dialog = screen.getByRole("dialog", { name: "Giỏ hàng" });
    expect(dialog.contains(document.activeElement)).toBe(true);
    for (let i = 0; i < 12; i += 1) {
      await userEvent.tab();
      expect(dialog.contains(document.activeElement)).toBe(true);
    }
    await userEvent.keyboard("{Escape}");
    expect(document.activeElement).toBe(addButton);
  });

  it("hộp chi tiết sản phẩm trả focus về thẻ sản phẩm khi đóng", async () => {
    vi.stubGlobal("fetch", productsFetch());
    render(<HomePage />);
    await screen.findByText("Bàn phím cơ KPro Mini");
    const opener = screen.getByRole("button", { name: "Xem chi tiết Bàn phím cơ KPro Mini" });
    await userEvent.click(opener);
    expect(screen.getByRole("dialog", { name: "Bàn phím cơ KPro Mini" })).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: "Bàn phím cơ KPro Mini" })).not.toBeInTheDocument();
    expect(document.activeElement).toBe(opener);
  });

  it("hết hàng khi đặt thì cập nhật giỏ theo tồn kho mới", async () => {
    let soldOut = false;
    const fetchMock = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
      const path = String(url);
      if (path.endsWith("/api/orders") && init?.method === "POST") {
        soldOut = true; // người khác vừa mua, chỉ còn 1
        return Promise.resolve(jsonResponse({ detail: "Sản phẩm Tai nghe chỉ còn 1 sản phẩm" }, 409));
      }
      if (path.endsWith("/api/products/p001")) return Promise.resolve(jsonResponse(makeProduct({ stock: 1 })));
      const list = soldOut ? [makeProduct({ stock: 1 }), products[1]] : products;
      return Promise.resolve(jsonResponse({ products: list, categories: ["Tất cả"] }));
    });
    vi.stubGlobal("fetch", fetchMock);
    window.localStorage.setItem("shopai.cart.v1", JSON.stringify([{ product: makeProduct(), quantity: 3 }]));
    render(<HomePage />);
    await screen.findByText("Bàn phím cơ KPro Mini");
    // Lần tải danh sách đầu tiên còn tồn kho 3 nên giỏ giữ 3.
    await userEvent.click(screen.getByRole("button", { name: /Mở giỏ hàng/ }));
    await fillCheckout();
    await userEvent.click(screen.getByRole("button", { name: "Đặt hàng" }));
    expect(await screen.findByText(/Giỏ hàng vừa được cập nhật/)).toBeInTheDocument();
    expect(screen.getByText("Đã đạt số lượng còn trong kho.")).toBeInTheDocument();
  });
});

describe("CartDrawer", () => {
  function renderDrawer(overrides: Partial<React.ComponentProps<typeof CartDrawer>> = {}) {
    const props = {
      open: true,
      items: [{ product: makeProduct(), quantity: 1 }],
      onClose: vi.fn(),
      onUpdateQuantity: vi.fn(),
      onRemove: vi.fn(),
      onOrderCreated: vi.fn(),
      ...overrides
    };
    render(<CartDrawer {...props} />);
    return props;
  }

  it("gửi lại sau lỗi mạng dùng cùng Idempotency-Key", async () => {
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce(jsonResponse({ id: "OD1004", items: [] }, 200));
    vi.stubGlobal("fetch", fetchMock);
    const props = renderDrawer();
    await fillCheckout();
    await userEvent.click(screen.getByRole("button", { name: "Đặt hàng" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Không kết nối được");
    await userEvent.click(screen.getByRole("button", { name: "Đặt hàng" }));
    await waitFor(() => expect(props.onOrderCreated).toHaveBeenCalled());
    const keys = fetchMock.mock.calls.map((call) => call[1].headers["Idempotency-Key"]);
    expect(keys[0]).toBeTruthy();
    expect(keys[1]).toBe(keys[0]);
  });

  it("không đóng được khi đang gửi đơn", async () => {
    vi.stubGlobal("fetch", vi.fn().mockReturnValue(new Promise(() => {})));
    const props = renderDrawer();
    await fillCheckout();
    await userEvent.click(screen.getByRole("button", { name: "Đặt hàng" }));
    fireEvent.keyDown(document, { key: "Escape" });
    expect(props.onClose).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Đóng giỏ hàng" })).toBeDisabled();
  });

  it("chặn đặt khi quá 30 sản phẩm", () => {
    vi.stubGlobal("fetch", vi.fn());
    renderDrawer({
      items: Array.from({ length: 4 }, (_, i) => ({ product: makeProduct({ id: `p00${i}`, stock: 20 }), quantity: 10 }))
    });
    expect(screen.getByText(/Mỗi đơn tối đa 30 sản phẩm, giỏ đang có 40/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Đặt hàng" })).toBeDisabled();
  });
});

describe("ChatWidget", () => {
  it("mở thì focus ô nhập, Esc đóng và trả focus về nút mở", async () => {
    render(<ChatWidget />);
    await userEvent.click(screen.getByRole("button", { name: "Mở chat hỗ trợ" }));
    expect(document.activeElement).toBe(screen.getByLabelText("Câu hỏi"));
    await userEvent.keyboard("{Escape}");
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Mở chat hỗ trợ" }));
  });

  it("đổi chế độ thì bỏ nhãn bot dự phòng cũ", async () => {
    vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches: true }));
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse({ conversation_id: "c", mode: "with_context", reply: "ok", used_context: true, source: "fallback", messages: [] })
      )
    );
    render(<ChatWidget />);
    await userEvent.type(screen.getByLabelText("Câu hỏi"), "xin chào{enter}");
    expect(await screen.findByText(/bot dự phòng/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Không nhớ" }));
    expect(screen.queryByText(/bot dự phòng/)).not.toBeInTheDocument();
  });
});
