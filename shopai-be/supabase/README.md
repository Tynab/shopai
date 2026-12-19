# PostgreSQL / Supabase

Chạy hai file sau trong Supabase SQL Editor hoặc bất kỳ client PostgreSQL nào đang kết nối tới database:

1. `schema.sql`
2. `seed.sql`

`seed.sql` dùng `on conflict ... do update` nên chạy lại nhiều lần được (tồn kho và số đã bán sẽ về giá trị mẫu).

Khi chạy bằng Docker Compose ở thư mục gốc, hai file này được nạp tự động lúc tạo database lần đầu.

Sau đó điền thông tin kết nối vào:

```txt
shopai-be/.env
```

Các giá trị cần có:

```bash
DB_HOST=your-db-host
DB_PORT=5432
DB_USER=your-db-user
DB_PASSWORD=your-db-password
DB_DATABASE=postgres
DB_SSLMODE=require
```

Với Supabase, lấy các giá trị này ở `Project Settings` > `Database` > `Connection string` hoặc `Connection parameters`.

Backend tự dùng PostgreSQL khi có `DB_HOST`, `DB_USER` và `DB_DATABASE`; thiếu thì dùng dữ liệu mẫu.
