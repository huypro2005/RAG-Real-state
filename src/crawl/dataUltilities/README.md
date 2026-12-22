# Dữ liệu tiện ích (POI)

| File | Nội dung | Số dòng |
|---|---|---|
| `poi_schools.csv` | Trường học từ mầm non đến THPT | 4.660 |
| `poi_hospitals.csv` | Bệnh viện, phòng khám | 376 |
| `poi_markets.csv` | Chợ | 231 |

Dữ liệu đang dùng nằm ở bảng [`pois`](../../../docs/database.md#pois--tiện-ích) của `housing_dev`, chép từ DB `housing` cũ bằng
`scripts/migrate_legacy_data.py`. Chưa có script nạp thẳng CSV vào `pois`.

## Lưu ý chất lượng

- Cột `address_new` của CSV chưa chắc là địa chỉ mới; không tự viết lại.
- `ownership` của bệnh viện để trống. Một số tọa độ chỉ là ước lượng: xem `location_precision`, `geocode_confidence`.
- 847 POI ghi "Thành phố Thủ Đức", không tách được thành Quận 2, Quận 9 hay Thủ Đức cũ.

Nguồn chính thức để bổ sung trường học: `https://gis.hcm.edu.vn/` (tìm: `/api/data/schools/search?q=`,
chi tiết: `/api/data/schools/detail?id_truong=`), có tên, loại hình, địa chỉ và tọa độ.

## Phần cũ, không dùng

`schema.sql`, `postgres/` và các script `tools/*pois*.py` thuộc thiết kế 5 schema trước đây. `schema.sql` có `DROP TABLE`, đừng chạy.
