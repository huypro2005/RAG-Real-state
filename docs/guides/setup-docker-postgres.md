# Dựng và khôi phục database

PostgreSQL (PostGIS + pgvector) chạy trong container `housing-postgres`, cổng **5433**, user `postgres`.
`housing_dev` là DB làm việc. `housing` là DB cũ, chỉ đọc. Postgres cài trên Windows (cổng 5432) không dùng, vì Smart App Control
chặn `vector.dll`.

Lệnh viết cho PowerShell, chạy tại **thư mục gốc**. Git Bash: thêm `MSYS_NO_PATHCONV=1` trước `docker exec`/`docker cp`.

## 1. Bật Docker Desktop

Chờ đến khi `docker info` không báo lỗi.

## 2. Tạo `.env`

Theo [bảng cấu hình](setup-manual.md#tạo-file-env). Mật khẩu trong `POSTGRES_PASSWORD` chỉ có tác dụng **lần đầu** tạo volume; đổi sau đó
phải dùng `ALTER USER postgres PASSWORD '...'`.

## 3. Bật container

```powershell
cd src\web\housing-backend
docker compose up -d db        # lần đầu tự build image, vài phút
cd ..\..\..
do { Start-Sleep 3 } until ((docker exec housing-postgres pg_isready -h 127.0.0.1 -U postgres -d housing_dev) -match 'accepting')
```

Dòng `pull access denied for housing-postgres` ở lần đầu là bình thường.

## 4. Nạp dữ liệu: chọn một trong hai đường

Bỏ qua nếu lệnh này in số lớn hơn 0:

```powershell
docker exec housing-postgres psql -U postgres -d housing_dev -At -c "select count(*) from listings"
```

### 4A. Khôi phục từ backup

⚠️ Lệnh **xóa** `housing_dev` và `housing` trong container rồi tạo lại từ file dump.

```powershell
$stamp = '20261114'   # ngày trong tên file của bạn, xem: ls backup\*.dump
foreach ($db in 'housing_dev', 'housing') {     # không có file housing_*.dump thì bỏ 'housing'
  docker exec housing-postgres psql -U postgres -d postgres -c "DROP DATABASE IF EXISTS $db WITH (FORCE)" -c "CREATE DATABASE $db"
  docker cp "backup\${db}_$stamp.dump" housing-postgres:/tmp/r.dump
  docker exec housing-postgres pg_restore -U postgres -d $db --no-owner --exit-on-error /tmp/r.dump
}
docker exec housing-postgres rm -f /tmp/r.dump
```

`pg_restore` không in gì là thành công. So số dòng với [bảng trong backup/README.md](../../backup/README.md#file-hiện-có), chép lại thư mục
`models\`, rồi chạy `alembic upgrade head` (bước 1 của 4B) nếu bản backup cũ hơn code.

### 4B. Dựng từ đầu

Làm đúng thứ tự; tiện ích (POI) phải có trước khi nạp tin.

```powershell
$PY = (Resolve-Path .\.venv\Scripts\python.exe).Path
cd src\web\housing-backend
$env:DATABASE_URL = ((Get-Content .env) -match '^DATABASE_URL=')[0] -replace '^DATABASE_URL=', ''
& $PY -m alembic upgrade head                 # 1. bảng, extension, hàm SQL
& $PY scripts\seed_address.py                 # 2. địa chỉ (chạy lại sau khi nâng lên migration 0007)
$src = $env:DATABASE_URL -replace '/housing_dev$', '/housing'
& $PY scripts\migrate_legacy_data.py --source-url $src --target-url $env:DATABASE_URL   # 3. POI, nhãn quận, tin cũ
cd ..\..\..
```

Bước 3 cần DB `housing` cũ (khôi phục như 4A). Chưa có cách khác để nạp POI: `tools/import_pois.py` thuộc thiết kế cũ. Thiếu POI thì tin vẫn
nạp được nhưng số tiện ích quanh nhà bằng 0.

Sau đó [nạp tin đăng](setup-manual.md#5-làm-sạch-và-nạp-tin-vào-db).

## 5. Kiểm tra

```powershell
docker exec housing-postgres psql -U postgres -d housing_dev -c "select '[1,2,3]'::vector <=> '[1,2,4]'::vector as cosine, postgis_version()"
```

## Vận hành

| Việc | Lệnh (trong `src\web\housing-backend`) |
|---|---|
| Bật / tắt, giữ dữ liệu | `docker compose up -d db` / `docker compose stop db` |
| Vào psql | `docker exec -it housing-postgres psql -U postgres -d housing_dev` |
| Xóa sạch | `docker compose down -v` ⚠️ mất **toàn bộ** dữ liệu, [backup](../../backup/README.md) trước |

## Sự cố

| Triệu chứng | Cách xử lý |
|---|---|
| `port is already allocated` | Đổi `POSTGRES_PORT` và ba `DATABASE_URL` |
| `failed to connect to the docker API` | Docker Desktop chưa chạy |
| `password authentication failed` | Mật khẩu trong `DATABASE_URL` khác lúc tạo volume |
| `pg_restore: ... already exists` | DB đích chưa trống: chạy lại 4A từ dòng `DROP DATABASE` |
| `type "vector" does not exist` | DB chưa có extension: làm lại mục 4 |
| `... Application Control policy has blocked this file` | Windows chặn thư viện Python: [chạy bằng Docker](../../README.md#chạy-bằng-docker) |
