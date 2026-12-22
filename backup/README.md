# Backup database

Thư mục chứa dump PostgreSQL và file mô hình. Chỉ README này nằm trong Git; dump nặng và chứa dữ liệu thật, đừng gửi công khai.

| Nội dung | Tên |
|---|---|
| `housing_dev` (DB làm việc) | `housing_dev_YYYYMMDD.dump` |
| `housing` (DB cũ, chỉ đọc) | `housing_YYYYMMDD.dump` |
| Mô hình giá | thư mục `models_YYYYMMDD\` |

Lệnh viết cho PowerShell, chạy tại thư mục gốc. Dùng `pg_dump` **trong container**: bản cài trên Windows không đọc được vector.

## 1. Trước khi backup

1. `docker ps` thấy `housing-postgres ... (healthy)`.
2. Tắt backend, Prediction Server, pipeline. Không còn lần train đang chạy (lệnh phải in `0`):
   ```powershell
   docker exec housing-postgres psql -U postgres -d housing_dev -At -c "select count(*) from price_model_runs where status = 'running'"
   ```
3. Schema mới nhất: trong `src\web\housing-backend`, `alembic check` in `No new upgrade operations detected.`

## 2. Backup

```powershell
$stamp = Get-Date -Format yyyyMMdd
docker exec housing-postgres pg_dump -U postgres -d housing_dev -Fc --no-owner -f /tmp/b.dump
docker cp housing-postgres:/tmp/b.dump "backup\housing_dev_$stamp.dump"
docker exec housing-postgres pg_dump -U postgres -d housing -Fc --no-owner -f /tmp/b.dump
docker cp housing-postgres:/tmp/b.dump "backup\housing_$stamp.dump"
docker exec housing-postgres rm -f /tmp/b.dump
New-Item -ItemType Directory -Force "backup\models_$stamp" | Out-Null
Copy-Item -Force models\* "backup\models_$stamp\"
```

Không có DB `housing` thì bỏ hai dòng đó. Cất riêng các file `.env`; không đưa vào Git.

## 3. Kiểm tra bản backup (bắt buộc)

Khôi phục thử vào DB tạm, cùng cửa sổ vừa backup. Hai dòng số in ra phải giống nhau:

```powershell
$count = "select (select count(*) from listings), (select count(*) from pois), (select count(*) from listing_embeddings), (select count(*) from price_model_runs), (select count(*) from wards_new)"
docker exec housing-postgres psql -U postgres -d postgres -c "CREATE DATABASE housing_test"
docker cp "backup\housing_dev_$stamp.dump" housing-postgres:/tmp/t.dump
docker exec housing-postgres pg_restore -U postgres -d housing_test --no-owner --exit-on-error /tmp/t.dump
docker exec housing-postgres psql -U postgres -d housing_test -At -c $count
docker exec housing-postgres psql -U postgres -d housing_dev -At -c $count
docker exec housing-postgres psql -U postgres -d postgres -c "DROP DATABASE housing_test"
docker exec housing-postgres rm -f /tmp/t.dump
```

## 4. Khôi phục

Theo [setup-docker-postgres.md mục 4A](../docs/guides/setup-docker-postgres.md#4a-khôi-phục-từ-backup), rồi chép lại mô hình:
`Copy-Item -Force backup\models_YYYYMMDD\* models\`.

## File hiện có

| File | Ghi chú |
|---|---|
| `housing_dev_20261114.dump` | Đủ vector. `listings` 12.931, `pois` 5.451, `wards_new` 169. **Cũ hơn DB hiện tại** |
| `housing_20261114.dump` | DB cũ: 7.603 tin, 5.267 POI |
| `models_20261114\` | Mô hình cùng ngày |
| `*_for_docker.dump`, `toc.dat`, `*.dat.gz` | Bản cũ, chỉ để tham khảo |

Giữ ít nhất hai bản gần nhất, một bản ở ổ khác. `docker compose down -v` xóa toàn bộ dữ liệu: luôn backup và kiểm tra trước.
Dump `housing_before_public_20261009.dump` và `data_ultilities.sql` từng bị commit nên vẫn còn trong lịch sử Git.
