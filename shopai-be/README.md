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
| `OPENAI_TIMEOUT_SECONDS` | `30` | Quá thời gian thì chuyển sang bot dự phòng |
| `OPENAI_REASONING_EFFORT` | trống | `minimal`/`low`/`medium`/`high` cho model có suy luận |
| `FRONTEND_ORIGIN` | `http://localhost:3000,http://127.0.0.1:3000` | Origin được gọi API (CORS), cách nhau bằng dấu phẩy |
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_DATABASE` | trống, `5432` | Kết nối PostgreSQL. Mật khẩu có thể trống nếu server không đòi |
| `DB_SSLMODE` | `require` | Đặt `disable` cho PostgreSQL chạy local/Docker |
| `CHAT_HISTORY_LIMIT` | `20` | Số tin nhắn gần nhất gửi kèm cho model |
| `CHAT_RATE_LIMIT_PER_MINUTE` | `20` | Số tin nhắn mỗi IP mỗi phút (0 = tắt) |

## API

| Method | Đường dẫn | Việc |
| --- | --- | --- |
| GET | `/api/health` | Trạng thái, nguồn dữ liệu, bot đang dùng (503 nếu mất kết nối database) |
| GET | `/api/products?search=&category=&max_price=&sort=` | Danh sách sản phẩm. `search` không phân biệt dấu; `sort`: `popular`, `price_asc`, `price_desc`, `rating` |
| GET | `/api/products/{id hoặc slug}` | Chi tiết sản phẩm |
| POST | `/api/orders` | Tạo đơn: kiểm tra và trừ tồn kho trong một transaction, trả 409 nếu không đủ hàng |
| GET | `/api/orders/{id}?phone=` | Tra đơn. Không kèm đúng số điện thoại đặt hàng thì tên, số điện thoại và địa chỉ bị che |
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
- Giới hạn tốc độ chat nằm trong bộ nhớ từng tiến trình. Chạy sau reverse proxy thì đặt `FORWARDED_ALLOW_IPS` bằng IP của proxy để uvicorn lấy đúng IP khách.
- `schema.sql` bật Row Level Security cho mọi bảng để anon key của Supabase không đọc được đơn hàng qua REST API. Backend kết nối bằng chủ sở hữu bảng nên vẫn đọc ghi bình thường.
- Tìm kiếm không dấu được làm ở tầng ứng dụng, đủ cho catalog demo. Catalog lớn nên chuyển sang `unaccent` + full text search của PostgreSQL.
