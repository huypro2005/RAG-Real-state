# Crawler tin đăng batdongsan.com.vn

Hai bước: lấy link từ trang danh sách, rồi mở từng link để trích dữ liệu. Cần Google Chrome; ChromeDriver tự tải.

```powershell
# tại thư mục gốc, cài một lần
$PY = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $PY -m pip install -r src\crawl\crawlProperties\requirements.txt
cd src\crawl\crawlProperties
```

| Việc | Lệnh |
|---|---|
| Lấy link trang 1–25 → `linkNhaDat.txt` | `& $PY .\1_GetLinkNhaDat.py --start-page 1 --end-page 25` |
| Trích chi tiết từ link thứ 501 → `data.json` | `& $PY .\2_LocDataLink.py --start-index 501` |
| Chạy thử 20 link | `& $PY .\2_LocDataLink.py --limit 20` |
| Chạy cả hai bước | `& $PY .\crawl_data.py --start-page 1 --end-page 25 --start-index 1` |
| Chỉ một bước | thêm `--skip-details` (chỉ lấy link) hoặc `--skip-links` (chỉ trích) |

Tham số chung: `--workers 5` (số Chrome cùng lúc), `--retries 3`, `--launch-delay 0.3` (giây giữa hai lần mở Chrome).
Đầy đủ: thêm `--help`.

## Kết quả

- Mọi file đều **ghi nối tiếp**, mỗi dòng một JSON (JSON Lines), không commit vào Git.
- Link trùng không ghi lại. `data.json` có thể trùng nếu chạy lại cùng phạm vi; pipeline sẽ bỏ trùng.
- Tin thiếu giá hoặc diện tích, và link lỗi sau khi thử lại, nằm trong `data_errors.json`.
- `--start-index` đếm từ 1, sau khi đã bỏ dòng rỗng và link trùng.

Bước tiếp theo: [nạp vào DB bằng pipeline](../../pipeline/README.md).

## Dừng

`Ctrl+C`: ngừng mở Chrome mới, đóng các Chrome đang chạy; dữ liệu đã ghi vẫn còn. Nếu không dừng được, mở cửa sổ khác và
dùng PID chương trình in ra lúc khởi động:

```powershell
taskkill /PID <PID> /T /F
```

Đừng dùng `taskkill /IM python.exe`: lệnh đó tắt mọi chương trình Python.

## Khi website đổi giao diện

Selector từng field và độ phủ nằm trong [analysis/](analysis/). Sửa ở [listing_extractor.py](listing_extractor.py).
