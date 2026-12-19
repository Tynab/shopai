# ShopAI

Demo sàn thương mại điện tử mini có trợ lý AI chăm sóc khách hàng: tư vấn sản phẩm theo nhu cầu và ngân sách, tra đơn hàng, trả lời chính sách giao hàng, đổi trả, bảo hành. Bot có hai chế độ để so sánh: **nhớ ngữ cảnh** (hỏi nối tiếp được như "cái màu đen còn không?") và **không nhớ ngữ cảnh**.

| Thư mục | Nội dung |
| --- | --- |
| [`shopai-fe`](shopai-fe) | Giao diện Next.js 16, React 19, TypeScript, Tailwind CSS |
| [`shopai-be`](shopai-be) | API FastAPI, PostgreSQL (Supabase hoặc server bất kỳ) hoặc dữ liệu mẫu, OpenAI |

```txt
Trình duyệt ──► shopai-fe (Next.js :3000)
     │
     └────────► shopai-be (FastAPI :8000) ──► PostgreSQL / dữ liệu mẫu
                                          └─► OpenAI (tùy chọn, có bot dự phòng)
```

## Chạy nhanh bằng Docker Compose

```bash
cp .env.example .env
# điền POSTGRES_PASSWORD (ví dụ: openssl rand -hex 16), tùy chọn OPENAI_API_KEY
docker compose up --build
```

- Web: http://localhost:3000
- API và tài liệu: http://localhost:8000/docs

Database được tạo từ `shopai-be/supabase/schema.sql` và `seed.sql` ở lần chạy đầu. Muốn làm lại từ đầu: `docker compose down -v`.

Không có `OPENAI_API_KEY` thì bot vẫn chạy bằng bộ luật dự phòng (không tốn phí), khung chat ghi "bot dự phòng".

## Chạy từng phần khi phát triển

```bash
# Backend: không cần database, tự dùng dữ liệu mẫu nếu để trống DB_HOST
cd shopai-be
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000

# Frontend
cd shopai-fe
npm install
cp .env.example .env.local
npm run dev
```

Chi tiết cấu hình, API và cách chạy test: [shopai-be/README.md](shopai-be/README.md), [shopai-fe/README.md](shopai-fe/README.md), [shopai-be/supabase/README.md](shopai-be/supabase/README.md).

## Thử bot

- "Tôi muốn mua tai nghe dưới 500k", rồi "Cái màu đen còn hàng không?" (đổi sang "Không nhớ" để thấy bot không biết "cái đó" là gì)
- "Kiểm tra đơn OD1001"
- "Chính sách đổi trả thế nào?", "Giao hàng mấy ngày?"

## Kiểm tra

CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) chạy trên mỗi pull request:

- Backend: `ruff`, `pytest` trên cả dữ liệu mẫu và PostgreSQL 16
- Frontend: ESLint, TypeScript, Vitest, `next build`, `npm audit`
- Docker Compose: dựng cả hệ thống, tạo đơn và hỏi bot qua API thật
