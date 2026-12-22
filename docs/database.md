# Database `housing_dev`

Giải thích bảng và cột. Nguồn chuẩn: model trong `src/web/housing-backend/app/db/models/` và migration Alembic.
Mọi bảng ở schema `public`. (Sơ đồ `housing-database.drawio` vẽ thiết kế cũ 5 schema.)

```text
provinces_old ◄─ districts_old ◄─┬─ wards_old ◄── ward_mappings ──► wards_new ─► provinces_new
                    ▲   ▲        ├─ streets_old                       ▲   └◄─ streets_new
     district_label ┘   └────────┴── listings (3 FK địa chỉ) ─────────┘
pois ──(khoảng cách)──► listing_spatial_features ◄─1:1─ listings ─1:1─► listing_embeddings
```

**Khóa:** mọi bảng có `id` tự tăng và khóa ngoài trỏ vào `id`. Mã của batdongsan nằm ở cột riêng có UNIQUE:
`source_id` (quận/phường/đường), `code` (tỉnh, `'SG'`, không phải mã hành chính `'79'`), `listing_id` (tin).

## Địa chỉ

Nạp từ `data/address_data/` bằng `scripts/seed_address.py` (chạy lại không đổi kết quả).

| Bảng | Nội dung | Số dòng |
|---|---|---|
| `provinces_old`, `provinces_new` | Tỉnh trước / từ 2025 | 63, 34 |
| `districts_old` | Quận/huyện cũ của TP.HCM | 24 |
| `wards_old`, `wards_new` | Phường cũ / mới của TP.HCM | 346, 169 |
| `streets_old`, `streets_new` | Đường theo quận cũ / phường mới | 9.169, 34.091 |
| `ward_mappings` | Phường cũ ↔ phường mới (nhiều-nhiều) | 308 |

- Tên đầy đủ = `prefix + ' ' + name`; `prefix` có thể rỗng (`'Quận 1'`). Chữ giữ nguyên như nguồn.
- Cùng một đường có mặt ở nhiều quận/phường, nên UNIQUE là `(source_id, district_id)` và `(source_id, ward_id)`.
- batdongsan có cả `Quận 2`, `Quận 9` **và** `Thành phố Thủ Đức`; phường của Quận 2, 9 lặp lại trong Thủ Đức với ID khác.
- Phần mới gồm cả phường của Bình Dương, Bà Rịa – Vũng Tàu cũ vì batdongsan không tách.
- `ward_mappings` nạp từ [ward_mappings.csv](../data/address_data/readme.md), nối bằng tên khớp **chính xác**; sai một tên thì script dừng.
  31 phường cũ bị tách cho nhiều phường mới; 7 phường mới trải trên nhiều quận cũ.
- Lọc tin theo `listings.old_ward_id` / `new_ward_id`, không suy qua `ward_mappings`.

## `pois` — tiện ích

5.451 dòng: 4.844 trường học (có 184 trường ĐH/CĐ), 376 bệnh viện, 231 chợ.

| Cột | Ý nghĩa |
|---|---|
| `poi_type` | `truong_hoc` / `benh_vien` / `cho` |
| `poi_subtype` | `Mầm non`, `THPT`, `Đại học`, `Phòng khám`… |
| `name`, `address_old`, `address_new` | Tên, địa chỉ như nguồn |
| `latitude`, `longitude`, `geom` | Tọa độ; `geom` tự sinh, index GiST |
| `ownership`, `school_level_codes` | Công lập/ngoài công lập; cấp học (`mn`, `th`, `thcs`, `thpt`) |

Không có khóa ngoài sang bảng địa chỉ: nguồn khác batdongsan, không nối chắc chắn được.

## `listings`

Do `python -m src.pipeline` ghi (upsert theo `listing_id`). Chỉ tin **bán** ở 24 quận/huyện TP.HCM cũ.

| Cột | Ý nghĩa |
|---|---|
| `listing_id`, `listing_url`, `title`, `description` | Mã tin, link, tiêu đề, mô tả gốc |
| `transaction_type`, `property_type` | `Bán`; loại nhà nguyên văn (`Nhà riêng`, `Căn hộ chung cư`…) |
| `price`, `price_per_m2`, `area` | Triệu VND, triệu/m² (số website hiển thị), m² |
| `frontage`, `road_width` | Mặt tiền, đường vào (m) |
| `bedrooms`, `bathrooms`, `floors`, `interior` | Phòng ngủ, phòng vệ sinh, số tầng, nội thất |
| `legal`, `legal_group` | Pháp lý gốc; nhóm `so_do_so_hong` / `dang_cho_so` / `hop_dong_mua_ban` / `khac` |
| `province_old`, `district_old`, `old_ward`, `old_address`, `old_address_detail` | Địa chỉ cũ dạng chữ |
| `new_address`, `new_ward`, `new_city` | Địa chỉ mới, chỉ khi website có ghi |
| `old_district_id`, `old_ward_id`, `new_ward_id` | FK địa chỉ, `NULL` nếu không khớp đúng một dòng |
| `latitude`, `longitude`, `geom` | Tọa độ; `geom` tự sinh |
| `posted_at`, `expired_at` | Ngày đăng, ngày hết hạn |
| `quality_flags` | Cờ chất lượng (`price_per_m2_mismatch`, `frontage_exceeds_area`…) |
| `first_loaded_at`, `updated_at` | Lần nạp đầu, lần nội dung đổi gần nhất |

## `listing_spatial_features`

Một dòng mỗi tin có tọa độ.

| Cột | Ý nghĩa |
|---|---|
| `{school,hospital,market}_count_{1km,3km}` | Số tiện ích trong bán kính |
| `nearest_{school,hospital,market}_{name,m}` | Tiện ích gần nhất và khoảng cách (m) |

## `listing_embeddings`

| Cột | Ý nghĩa |
|---|---|
| `embedding_text` | Phần đem embed: loại nhà, quận, tiêu đề, mô tả (đã bỏ số điện thoại). Không có giá, diện tích vì SQL lọc chính xác hơn |
| `rag_document` | Văn bản đầy đủ của tin: giá, pháp lý, địa chỉ, tiện ích, link |
| `embedding` | `vector(1024)` bge-m3, so bằng cosine `<=>` |
| `content_hash`, `model_name` | Chỉ embed lại khi nội dung hoặc model đổi |

## Dự đoán giá

- `district_label`: nhãn 0–23 của 24 quận cho mô hình (Quận 2 = 13). **Không phải mã hành chính.**
- `price_model_runs`: mỗi lần train một dòng: lý do, trạng thái, số dòng train/test, chỉ số, các ứng viên, đường dẫn file mô hình,
  dữ liệu biểu đồ cho dashboard. Đúng một dòng `is_active = true`.

## Hàm SQL

| Hàm | Việc |
|---|---|
| `nearby(lon, lat, radius_m, filter_type)` | Tiện ích quanh một điểm, gần nhất trước. **Kinh độ trước, vĩ độ sau** |
| `refresh_listing_address_ids()` | Điền ba FK địa chỉ của tin (khớp tên chính xác) |
| `refresh_spatial_features()` | Tính lại `listing_spatial_features` |

Pipeline tự gọi hai hàm `refresh_*` sau mỗi lần nạp. Đổi `pois` thì chạy lại `refresh_spatial_features()` và
`python -m src.pipeline --embed-only` để cập nhật `rag_document`.
