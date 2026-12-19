"use client";

import { Minus, Plus, ShoppingBag, Trash2, X } from "lucide-react";
import { FormEvent, useState } from "react";
import { createOrder, errorText } from "@/lib/api";
import { type CheckoutForm, cartTotal, MAX_QUANTITY, normalizePhone, validateCheckout } from "@/lib/cart";
import { formatVnd } from "@/lib/format";
import type { CartItem, Order } from "@/lib/types";
import { useEscapeKey } from "@/lib/use-escape-key";

type CartDrawerProps = {
  open: boolean;
  items: CartItem[];
  onClose: () => void;
  onUpdateQuantity: (productId: string, quantity: number) => void;
  onRemove: (productId: string) => void;
  onOrderCreated: (order: Order) => void;
};

const EMPTY_FORM: CheckoutForm = { customerName: "", phone: "", address: "" };
const FIELD_CLASS =
  "w-full rounded-md border bg-white px-3 text-base outline-none focus:border-brand-orange sm:text-sm aria-[invalid=true]:border-rose-400";

export function CartDrawer({ open, items, onClose, onUpdateQuantity, onRemove, onOrderCreated }: CartDrawerProps) {
  const [form, setForm] = useState<CheckoutForm>(EMPTY_FORM);
  const [touched, setTouched] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  useEscapeKey(open, onClose);

  const total = cartTotal(items);
  const fieldErrors = touched ? validateCheckout(form) : {};

  function update(field: keyof CheckoutForm, value: string) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  async function handleCheckout(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!items.length || submitting) return;
    setTouched(true);
    if (Object.keys(validateCheckout(form)).length) return;

    setSubmitting(true);
    setError("");
    try {
      const order = await createOrder({
        customer_name: form.customerName.trim(),
        phone: normalizePhone(form.phone),
        address: form.address.trim(),
        items: items.map((item) => ({ product_id: item.product.id, quantity: item.quantity }))
      });
      onOrderCreated(order);
      setTouched(false);
      onClose();
    } catch (checkoutError) {
      setError(errorText(checkoutError, "Không thể tạo đơn hàng"));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className={`fixed inset-0 z-40 ${open ? "pointer-events-auto" : "pointer-events-none"}`} aria-hidden={!open}>
      <div
        className={`absolute inset-0 bg-slate-950/30 transition-opacity ${open ? "opacity-100" : "opacity-0"}`}
        onClick={onClose}
      />
      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby="cart-title"
        inert={!open}
        className={`absolute right-0 top-0 flex h-full w-full max-w-md flex-col bg-white shadow-panel transition-transform duration-300 ${
          open ? "translate-x-0" : "translate-x-full"
        }`}
      >
        <header className="flex h-16 items-center justify-between border-b border-slate-200 px-5">
          <div className="flex items-center gap-2">
            <ShoppingBag className="h-5 w-5 text-brand-orange" />
            <h2 id="cart-title" className="text-base font-bold text-slate-900">
              Giỏ hàng
            </h2>
          </div>
          <button
            type="button"
            className="rounded-md p-2 text-slate-500 hover:bg-slate-100"
            onClick={onClose}
            aria-label="Đóng giỏ hàng"
          >
            <X className="h-5 w-5" />
          </button>
        </header>

        <form className="flex min-h-0 flex-1 flex-col" onSubmit={handleCheckout} noValidate>
          <div className="flex-1 overflow-y-auto px-5 py-4">
            {items.length ? (
              <div className="space-y-4">
                {items.map((item) => {
                  const atMax = item.quantity >= Math.min(item.product.stock, MAX_QUANTITY);
                  return (
                    <div key={item.product.id} className="flex gap-3 border-b border-slate-100 pb-4">
                      <img
                        src={item.product.image_url}
                        alt={item.product.name}
                        className="h-20 w-20 rounded-md object-cover"
                      />
                      <div className="min-w-0 flex-1">
                        <p className="text-sm font-semibold leading-5 text-slate-900">{item.product.name}</p>
                        <p className="mt-1 text-sm font-bold text-brand-orange">{formatVnd(item.product.price)}</p>
                        <div className="mt-3 flex items-center gap-2">
                          <button
                            type="button"
                            className="rounded border border-slate-200 p-1 text-slate-600 hover:bg-slate-50"
                            onClick={() => onUpdateQuantity(item.product.id, item.quantity - 1)}
                            aria-label={`Giảm số lượng ${item.product.name}`}
                          >
                            <Minus className="h-4 w-4" />
                          </button>
                          <span className="w-8 text-center text-sm font-semibold" aria-label="Số lượng">
                            {item.quantity}
                          </span>
                          <button
                            type="button"
                            className="rounded border border-slate-200 p-1 text-slate-600 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                            onClick={() => onUpdateQuantity(item.product.id, item.quantity + 1)}
                            disabled={atMax}
                            aria-label={`Tăng số lượng ${item.product.name}`}
                          >
                            <Plus className="h-4 w-4" />
                          </button>
                          <button
                            type="button"
                            className="ml-auto rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                            onClick={() => onRemove(item.product.id)}
                            aria-label={`Xóa ${item.product.name} khỏi giỏ`}
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </div>
                        {atMax ? <p className="mt-1 text-xs text-slate-500">Đã đạt số lượng tối đa còn trong kho.</p> : null}
                      </div>
                    </div>
                  );
                })}

                <fieldset className="space-y-3 rounded-md border border-slate-200 bg-slate-50 p-4">
                  <legend className="px-1 text-sm font-bold text-slate-900">Thông tin giao hàng</legend>
                  <Field label="Họ tên" error={fieldErrors.customerName}>
                    {(props) => (
                      <input
                        {...props}
                        className={`${FIELD_CLASS} h-11`}
                        value={form.customerName}
                        onChange={(event) => update("customerName", event.target.value)}
                        autoComplete="name"
                        maxLength={100}
                        placeholder="Nguyễn Văn A"
                      />
                    )}
                  </Field>
                  <Field label="Số điện thoại" error={fieldErrors.phone}>
                    {(props) => (
                      <input
                        {...props}
                        className={`${FIELD_CLASS} h-11`}
                        value={form.phone}
                        onChange={(event) => update("phone", event.target.value)}
                        type="tel"
                        inputMode="tel"
                        autoComplete="tel"
                        maxLength={20}
                        placeholder="0901234567"
                      />
                    )}
                  </Field>
                  <Field label="Địa chỉ" error={fieldErrors.address}>
                    {(props) => (
                      <textarea
                        {...props}
                        className={`${FIELD_CLASS} min-h-20 resize-none py-2`}
                        value={form.address}
                        onChange={(event) => update("address", event.target.value)}
                        autoComplete="street-address"
                        maxLength={300}
                        placeholder="Số nhà, đường, quận/huyện, tỉnh/thành"
                      />
                    )}
                  </Field>
                </fieldset>
              </div>
            ) : (
              <div className="flex h-full flex-col items-center justify-center text-center text-slate-500">
                <ShoppingBag className="mb-3 h-10 w-10 text-slate-300" />
                <p className="text-sm">Giỏ hàng đang trống</p>
              </div>
            )}
          </div>

          <footer className="border-t border-slate-200 p-5">
            {error ? (
              <p role="alert" className="mb-3 rounded-md bg-rose-50 px-3 py-2 text-sm text-rose-700">
                {error}
              </p>
            ) : null}
            <div className="mb-4 flex items-center justify-between">
              <span className="text-sm text-slate-500">Tổng cộng</span>
              <span className="text-xl font-bold text-slate-900">{formatVnd(total)}</span>
            </div>
            <button
              type="submit"
              className="h-11 w-full rounded-md bg-brand-orange px-4 text-sm font-bold text-white transition hover:bg-orange-600 disabled:cursor-not-allowed disabled:bg-slate-300"
              disabled={!items.length || submitting}
            >
              {submitting ? "Đang tạo đơn..." : "Đặt hàng"}
            </button>
          </footer>
        </form>
      </aside>
    </div>
  );
}

type FieldProps = {
  label: string;
  error?: string;
  children: (props: { id: string; "aria-invalid": boolean; "aria-describedby"?: string }) => React.ReactNode;
};

function Field({ label, error, children }: FieldProps) {
  const id = `checkout-${label.toLowerCase().replace(/\s+/g, "-")}`;
  const errorId = `${id}-error`;
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-xs font-semibold text-slate-600">
        {label}
      </label>
      {children({ id, "aria-invalid": Boolean(error), "aria-describedby": error ? errorId : undefined })}
      {error ? (
        <p id={errorId} className="mt-1 text-xs text-rose-600">
          {error}
        </p>
      ) : null}
    </div>
  );
}
