import type { CartItem, Product } from "./types";

export const CART_STORAGE_KEY = "shopai.cart.v1";
export const MAX_QUANTITY = 99;
export const PHONE_PATTERN = /^(\+84|0)\d{9,10}$/;

function maxQuantity(product: Product) {
  return Math.min(product.stock, MAX_QUANTITY);
}

export function addItem(items: CartItem[], product: Product): CartItem[] {
  if (product.stock <= 0) return items;
  const existing = items.find((item) => item.product.id === product.id);
  if (existing) {
    return items.map((item) =>
      item.product.id === product.id ? { product, quantity: Math.min(item.quantity + 1, maxQuantity(product)) } : item
    );
  }
  return [...items, { product, quantity: 1 }];
}

export function setQuantity(items: CartItem[], productId: string, quantity: number): CartItem[] {
  return items
    .map((item) =>
      item.product.id === productId
        ? { ...item, quantity: Math.max(0, Math.min(Math.floor(quantity), maxQuantity(item.product))) }
        : item
    )
    .filter((item) => item.quantity > 0);
}

export function removeItem(items: CartItem[], productId: string): CartItem[] {
  return items.filter((item) => item.product.id !== productId);
}

/** Cập nhật giá/tồn kho trong giỏ theo dữ liệu mới nhất, bỏ sản phẩm đã hết hàng. */
export function refreshItems(items: CartItem[], products: Product[]): CartItem[] {
  const latest = new Map(products.map((product) => [product.id, product]));
  return items
    .map((item) => {
      const product = latest.get(item.product.id);
      if (!product) return item;
      return { product, quantity: Math.min(item.quantity, maxQuantity(product)) };
    })
    .filter((item) => item.quantity > 0);
}

export function cartQuantity(items: CartItem[]) {
  return items.reduce((sum, item) => sum + item.quantity, 0);
}

export function cartTotal(items: CartItem[]) {
  return items.reduce((sum, item) => sum + item.product.price * item.quantity, 0);
}

export function normalizePhone(phone: string) {
  return phone.replace(/[^\d+]/g, "");
}

export type CheckoutForm = { customerName: string; phone: string; address: string };

export function validateCheckout(form: CheckoutForm): Partial<Record<keyof CheckoutForm, string>> {
  const errors: Partial<Record<keyof CheckoutForm, string>> = {};
  if (form.customerName.trim().length < 2) errors.customerName = "Nhập họ tên (ít nhất 2 ký tự)";
  if (!PHONE_PATTERN.test(normalizePhone(form.phone))) errors.phone = "Số điện thoại không hợp lệ (ví dụ 0901234567)";
  if (form.address.trim().length < 8) errors.address = "Nhập địa chỉ giao hàng (ít nhất 8 ký tự)";
  return errors;
}

export function loadCart(): CartItem[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(CART_STORAGE_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (item): item is CartItem =>
        item &&
        typeof item === "object" &&
        typeof item.quantity === "number" &&
        item.quantity > 0 &&
        item.product &&
        typeof item.product.id === "string" &&
        typeof item.product.price === "number"
    );
  } catch {
    return [];
  }
}

export function saveCart(items: CartItem[]) {
  try {
    window.localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(items));
  } catch {
    // Trình duyệt chặn localStorage (chế độ riêng tư): giỏ hàng chỉ sống trong phiên.
  }
}
