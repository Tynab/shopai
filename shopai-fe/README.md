# shopai-fe

Giao diện Next.js 16 + TypeScript + Tailwind CSS cho ShopAI: danh sách sản phẩm, giỏ hàng, đặt hàng và khung chat với bot chăm sóc khách hàng.

## Chạy

```bash
npm install
cp .env.example .env.local
npm run dev
```

Mở `http://localhost:3000`. Backend (`../shopai-be`) cần chạy ở địa chỉ trong `NEXT_PUBLIC_API_BASE_URL`.

## Biến môi trường

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | `http://localhost:8000` | Địa chỉ backend mà trình duyệt gọi tới. Được nhúng lúc build, đổi thì phải build lại. |

## Lệnh

| Lệnh | Việc |
| --- | --- |
| `npm run dev` | Chạy dev server |
| `npm run lint` | ESLint |
| `npm run typecheck` | Sinh type route và kiểm tra TypeScript |
| `npm test` | Vitest + Testing Library |
| `npm run build` / `npm start` | Build và chạy bản production |

## Cấu trúc

```txt
app/          trang chính, layout, trang lỗi
components/   thẻ sản phẩm, hộp chi tiết, giỏ hàng, khung chat
lib/          gọi API, logic giỏ hàng, định dạng tiền, hook
tests/        test Vitest
```

Giỏ hàng lưu trong `localStorage` của trình duyệt và được cập nhật giá, tồn kho mỗi lần tải danh sách sản phẩm.
