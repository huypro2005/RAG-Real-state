# Quy ước dữ liệu tin đăng

Áp dụng từ crawler tới database. Tên field: `OUTPUT_FIELDS` trong
[listing_extractor.py](../src/crawl/crawlProperties/listing_extractor.py). Ý nghĩa từng cột: [database.md](database.md#listings).

## Đơn vị

Giá: triệu VND (24900 = 24,9 tỷ). Giá/m²: triệu VND/m². Diện tích: m². Khoảng cách: mét. Tọa độ: WGS84.

## Giá trị thiếu

- Field không có trên trang hoặc không trích được: `null`. Không tự điền bất kỳ field nào.
- `legal: null` là hợp lệ. "Hợp đồng mua bán" là giá trị pháp lý hợp lệ, giữ nguyên.
- Giá trị bất khả thi (vd. 900 tầng): pipeline đặt `null` và ghi vào `quality_flags`.

## Tin nào bị loại, ở bước nào

| Bước | Loại khi |
|---|---|
| Crawler | Không đọc được `price` hoặc `area` dạng số (gồm "Thỏa thuận"); ghi vào file lỗi |
| Pipeline | Thiếu mã tin, URL, tiêu đề, giá, diện tích, tọa độ; không phải tin bán; ngoài 24 quận/huyện TP.HCM cũ; diện tích quá nhỏ; giá/m² vô lý. Lý do nằm trong `listings_rejected.jsonl` |
| Gợi ý | Tin hết hạn (lọc lúc truy vấn, vẫn giữ trong DB) |

Luật và ngưỡng đầy đủ: `_reject_reasons` trong [listing_cleaner.py](../src/pipeline/listing_cleaner.py).

File crawl, dump và mô hình không commit vào Git.
