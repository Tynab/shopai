# shopai-be

Backend FastAPI cho ShopAI: sản phẩm, đơn hàng và bot chăm sóc khách hàng.

- Có `DB_HOST`: đọc/ghi PostgreSQL (Supabase hoặc server bất kỳ), xem [supabase/README.md](supabase/README.md).
- Không có `DB_HOST`: dùng dữ liệu mẫu trong bộ nhớ (`app/services/mock_data.py`, cùng nội dung với `supabase/seed.sql`), mất khi tắt server.
- Có `OPENAI_API_KEY`: bot trả lời bằng OpenAI. Không có key, OpenAI lỗi hoặc quá thời gian: bot luật dự phòng trả lời (trường `source` trong response cho biết bot nào đã trả lời).

## Chạy

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Tài liệu API: `http://127.0.0.1:8000/docs`.

## Biến môi trường

Xem đầy đủ trong [.env.example](.env.example). Các biến chính:

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `OPENAI_API_KEY` | trống | Để trống thì chỉ dùng bot dự phòng |
| `OPENAI_MODEL` | `gpt-5-mini` | Model chat |
| `OPENAI_TIMEOUT_SECONDS` | `15` | Quá thời gian thì chuyển sang bot dự phòng |
| `OPENAI_MAX_CONCURRENT`, `OPENAI_MAX_CALLS_PER_MINUTE` | `8`, `60` | Trần số cuộc gọi OpenAI cùng lúc và mỗi phút; vượt thì bot dự phòng trả lời ngay |
| `OPENAI_REASONING_EFFORT` | trống | `minimal`/`low`/`medium`/`high` cho model có suy luận |
| `FRONTEND_ORIGIN` | `http://localhost:3000,http://127.0.0.1:3000` | Origin được gọi API (CORS), cách nhau bằng dấu phẩy |
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_DATABASE` | trống, `5432` | Kết nối PostgreSQL. Mật khẩu có thể trống nếu server không đòi |
| `DB_SSLMODE`, `DB_SSLROOTCERT` | `require`, trống | `disable` cho PostgreSQL local/Docker; `verify-full` + file CA để kiểm tra chứng chỉ |
| `CHAT_HISTORY_LIMIT` | `20` | Số tin nhắn gần nhất gửi kèm cho model |
| `CHAT_RATE_LIMIT_PER_MINUTE` | `20` | Số tin nhắn mỗi IP mỗi phút (0 = tắt) |
| `ORDER_MAX_QUANTITY_PER_PRODUCT`, `ORDER_MAX_TOTAL_QUANTITY` | `10`, `30` | Số lượng tối đa mỗi sản phẩm và cả đơn |
| `ORDER_HOLD_HOURS` | `24` | Đơn "Chờ xác nhận" quá hạn tự hủy và trả tồn kho (0 = tắt) |
| `ORDER_RATE_LIMIT_PER_HOUR` | `10` | Số đơn mỗi IP và mỗi số điện thoại mỗi giờ |
| `ORDER_LOOKUP_RATE_LIMIT_PER_MINUTE` | `10` | Số lần tra đơn mỗi IP mỗi phút |

## API

| Method | Đường dẫn | Việc |
| --- | --- | --- |
| GET | `/api/live` | Tiến trình còn sống (không chạm database) |
| GET | `/api/health` | Trạng thái, nguồn dữ liệu, bot đang dùng (503 nếu mất kết nối database) |
| GET | `/api/products?search=&category=&max_price=&sort=` | Danh sách sản phẩm. `search` không phân biệt dấu; `sort`: `popular`, `price_asc`, `price_desc`, `rating` |
| GET | `/api/products/{id hoặc slug}` | Chi tiết sản phẩm |
| POST | `/api/orders` | Tạo đơn: kiểm tra và trừ tồn kho trong một transaction, 409 nếu không đủ hàng. Header `Idempotency-Key` (tùy chọn): gửi lại cùng mã thì nhận lại đơn cũ (200) thay vì tạo đơn mới |
| GET | `/api/orders/{id}` | Trạng thái, sản phẩm, tổng tiền của đơn. Không có tên, số điện thoại, địa chỉ |
| POST | `/api/orders/lookup` | `{"order_id", "phone"}`: đơn đầy đủ khi số điện thoại khớp; sai mã hay sai số đều trả 404 |
| POST | `/api/chat` | Hỏi bot. `mode`: `with_context` (nhớ lịch sử) hoặc `without_context` |

Lỗi trả về dạng `{"detail": "thông báo tiếng Việt"}`; lỗi dữ liệu đầu vào (422) có thêm `errors` theo từng trường.

## Kiểm tra

```bash
ruff check . && ruff format --check .
pytest
```

Mặc định test chạy với dữ liệu mẫu. Để chạy cùng bộ test trên PostgreSQL thật (schema và seed được nạp lại trước mỗi test, nên dùng database riêng):

```bash
TEST_DATABASE_HOST=127.0.0.1 TEST_DATABASE_PORT=5432 TEST_DATABASE_USER=postgres \
TEST_DATABASE_PASSWORD=... TEST_DATABASE_NAME=shopai_test pytest
```

## Ghi chú vận hành

- Lịch sử chat lưu trong bảng `conversations`/`messages` khi có PostgreSQL, ngược lại lưu trong bộ nhớ (giới hạn `CHAT_MAX_CONVERSATIONS`).
- Các giới hạn tốc độ (chat, đặt đơn, tra đơn, số cuộc gọi OpenAI) nằm trong bộ nhớ từng tiến trình: chạy N worker/replica thì giới hạn thực tế gấp N. Môi trường thật nên giới hạn thêm ở reverse proxy.
- Chạy sau reverse proxy thì đặt `FORWARDED_ALLOW_IPS` bằng đúng IP của proxy để uvicorn lấy IP thật của khách. Đừng đặt `*` khi cổng backend mở ra ngoài, vì khách có thể giả header `X-Forwarded-For` để né giới hạn.
- Chế độ dữ liệu mẫu chỉ dùng với 1 worker: mỗi worker có kho riêng trong bộ nhớ.
- Đơn mới giữ hàng `ORDER_HOLD_HOURS` giờ; chưa có trang quản trị để xác nhận đơn nên đơn quá hạn sẽ tự chuyển "Đã hủy" và trả tồn kho (kiểm tra khi có người xem danh sách sản phẩm hoặc đặt đơn).
- Lịch sử chat (có thể chứa thông tin khách tự gõ) lưu vô thời hạn trong bảng `messages`; cần chính sách xóa định kỳ nếu chạy thật.
- `schema.sql` bật Row Level Security cho mọi bảng để anon key của Supabase không đọc được đơn hàng qua REST API. Backend kết nối bằng chủ sở hữu bảng nên vẫn đọc ghi bình thường.
- Tìm kiếm không dấu được làm ở tầng ứng dụng, đủ cho catalog demo. Catalog lớn nên chuyển sang `unaccent` + full text search của PostgreSQL.
