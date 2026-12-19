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

## Ghi chú

- Giỏ hàng lưu trong `localStorage`, đồng bộ giữa các tab, được kiểm tra lại từng trường khi đọc và cập nhật giá, tồn kho mỗi lần tải danh sách sản phẩm. Khi backend báo hết hàng (409) hoặc sản phẩm không còn (404), giỏ tự lấy lại tồn kho mới.
- Mỗi lần bấm "Đặt hàng" gửi kèm `Idempotency-Key`; bấm lại sau lỗi mạng với cùng giỏ và thông tin sẽ nhận lại đơn cũ thay vì tạo đơn trùng.
- Giỏ hàng và hộp chi tiết sản phẩm là modal đúng chuẩn: nhận focus khi mở, giữ phím Tab bên trong, Esc để đóng, trả focus về chỗ cũ.
- Bản production gửi Content-Security-Policy chỉ cho phép gọi tới chính trang và `NEXT_PUBLIC_API_BASE_URL`; đổi địa chỉ backend thì phải build lại.
- Màu cam thương hiệu `#c93a1d` đạt tương phản 4.5:1 (WCAG AA) cho chữ và nút.
