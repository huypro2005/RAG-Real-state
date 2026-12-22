# Pipeline tin đăng: dữ liệu crawl → database

```text
*.json ─► ListingCleaner ─► ListingLoader: listings ─► FK địa chỉ ─► tiện ích quanh nhà ─► (--embed) ListingEmbedder
               └► output/listings/ (tin sạch, tin bị loại, báo cáo)
```

Cần trước: DB đã có bảng, địa chỉ và POI ([dựng DB](../../docs/guides/setup-docker-postgres.md#4-nạp-dữ-liệu-chọn-một-trong-hai-đường)).
Thiếu POI vẫn nạp được nhưng số tiện ích quanh nhà bằng 0.

## Chạy

Tại thư mục gốc, sau khi copy `src/pipeline/.env.example` thành `src/pipeline/.env`:

```powershell
$PY = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $PY -m src.pipeline --input src\pipeline\input\data.json src\pipeline\input\data14-11.json
```

| Tham số | Việc |
|---|---|
| `--input a.json b.json` | File JSON Lines, nhiều file được gộp và bỏ trùng. Mặc định `src/pipeline/input/data.json` |
| `--embed` | Nạp xong thì tạo embedding ([bật server Kaggle](../../docs/guides/setup-manual.md#6-tuỳ-chọn-tạo-embedding-để-gợi-ý-theo-ngữ-nghĩa)) |
| `--embed-only` | Chỉ tạo embedding cho tin đã có trong DB |
| `--db-url` | Thay cho `DATABASE_URL` |
| `--output-dir` | Nơi ghi kết quả làm sạch, mặc định `output/listings` |

**Chạy lại an toàn:** tin mới thì thêm, tin đổi thì cập nhật, tin y hệt thì bỏ qua, không xóa tin cũ.

## Các bước

| Bước | Việc |
|---|---|
| 1. Làm sạch | Chuẩn hóa chữ, số, ngày; sửa diện tích sai dấu hàng nghìn; giá trị bất khả thi đặt `null` và gắn cờ; bỏ trùng (giữ tin đăng mới nhất); loại tin lỗi kèm lý do |
| 2. Nạp `listings` | Upsert theo `listing_id` |
| 3. FK địa chỉ | Nối quận/phường bằng tên khớp chính xác, không khớp thì để trống |
| 4. Tiện ích | Đếm trường, bệnh viện, chợ trong 1 km và 3 km, tìm nơi gần nhất |
| 5. Embedding | Chỉ gọi API cho tin mới hoặc đổi nội dung; đứt giữa chừng thì chạy lại sẽ tiếp tục |

## Sửa luật làm sạch ([listing_cleaner.py](listing_cleaner.py))

| Muốn | Sửa ở |
|---|---|
| Đổi ngưỡng | Hằng số đầu class |
| Thêm luật loại tin | Một dòng trong `rules` của `_reject_reasons` (luật đứng trước thắng) |
| Thêm cờ chất lượng | Một dòng trong `flags` của `_fix_and_flag` |
| Thêm nhóm pháp lý | `LEGAL_GROUPS` |

## Giao diện web

Kéo thả file, xem tiến độ từng bước, tải báo cáo:

```powershell
& $PY -m src.pipeline.server        # mở http://127.0.0.1:8200
```

- Chọn được DB đích; `housing` bị chặn ở server. **Chạy thử** chỉ làm sạch, không ghi DB.
- Embedding và retrain mặc định tắt. Retrain báo xanh nghĩa là **đã gửi yêu cầu**, Prediction Server train ở nền.
- Mỗi lúc một lần chạy; bấm thêm thì báo đang bận. File tải lên bị xóa khi chạy xong.
- Lịch sử nằm ở `output/pipeline_runs/<run_id>/`, còn nguyên khi khởi động lại.
- Chỉ nghe ở `127.0.0.1`, không có đăng nhập.

Biến thêm trong `.env`: `PREDICTION_SERVER_URL`, `PREDICTION_SERVER_API_KEY` (retrain), `PIPELINE_MAX_UPLOAD_MB` (mặc định 100),
`PIPELINE_RUNS_DIR`.

## Test

```powershell
& $PY -m pytest src\tests -q
```

Hai test nạp DB chỉ chạy khi `DATABASE_URL` trỏ tới `housing_dev`, và tự hoàn tác.
