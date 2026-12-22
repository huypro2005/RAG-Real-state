# API backend

Base URL `http://localhost:8000/api/v1`. Kiểu dữ liệu đầy đủ và gọi thử: [Swagger](http://localhost:8000/docs).
JSON UTF-8, không cần đăng nhập. Giá: triệu VND; diện tích: m²; khoảng cách: mét.

## Endpoint

| Method | Đường dẫn | Việc |
|---|---|---|
| POST | `/chat` | Một lượt chat, chọn chế độ bằng `mode` |
| POST | `/reset` | Xóa hội thoại ở cả hai chế độ |
| POST | `/recommend/chat`, `/recommend/reset` | Bản riêng cho chế độ gợi ý |
| GET | `/recommend/map` | GeoJSON: tin gợi ý, tiện ích, địa điểm đang lọc |
| GET | `/listings/{listing_id}` | Chi tiết một tin |
| GET | `/pois/nearby` | Tiện ích quanh tọa độ (`lat`, `lon`, `radius_m`, `poi_type`, `limit`) |
| GET | `/price/options` | Danh mục loại nhà, quận, biên hợp lệ cho form |
| POST | `/price/geocode` | Tọa độ của địa chỉ trong quận |
| POST | `/price/predict` | Dự đoán giá từ form |
| GET | `/dashboard/models`, `/dashboard/models/{id}` | Các phiên bản mô hình giá; `id` là số hoặc `active` |
| GET | `/health` (không có `/api/v1`) | Kiểm tra server và DB |

## `POST /chat`

| Trường gửi | Ghi chú |
|---|---|
| `mode` | Bắt buộc: `recommendation` hoặc `prediction`. Server không tự đoán |
| `message` | 1–20.000 ký tự; chế độ gợi ý chỉ đọc 1.000 ký tự đầu |
| `conversation_id` | Bỏ trống ở lượt đầu, lượt sau gửi lại giá trị server trả. Mỗi chế độ một id riêng |
| `address_mode` | `old` (mặc định) hoặc `new`: cách hiểu tên nhập nhằng như "Tân Bình" ([quy tắc](tasks/address-mode.md#2-cách-hiểu-tên-khu-vực)) |
| `as_of` | `YYYY-MM-DD`, cố định "hôm nay" khi kiểm thử chế độ gợi ý |

### Trả về: chế độ gợi ý

| Trường | Ý nghĩa |
|---|---|
| `status` | `collecting` (đang hỏi thêm), `ready` (chờ "ok"), `ok`, `no_results`, `need_clarification`, `answered`, `out_of_scope` |
| `answer`, `summary` | Câu trả lời đầy đủ; bản bỏ phần từng tin (dùng khi vẽ tin bằng thẻ) |
| `constraints` | Điều kiện sau lượt này; server tự cộng dồn, không cần gửi lại |
| `listings` | Tối đa 5 tin, chỉ có sau khi người dùng nhắn "ok". `position` khớp "căn thứ N"; `days_left` âm là hết hạn; `coords_reliable=false` là tọa độ không chắc |
| `relax_options` | Cách nới khi không có tin: `description`, `result_count`, và `message` để gửi nguyên văn |
| `referenced_ids` | Tin được nhắc khi hỏi chi tiết, so sánh, so giá |
| `degraded` | `true`: embedding lỗi, đang xếp theo ngày đăng |
| `suggestions` | Chip trả lời nhanh, bấm là gửi nguyên văn |

### Trả về: chế độ dự đoán

| Trường | Ý nghĩa |
|---|---|
| `status` | `collecting` (đang hỏi), `ready` (chờ "ok"), `predicted`, `out_of_scope` |
| `fields`, `missing` | Thông tin đã biết (`ward` là phường người dùng nói, `district` là quận cũ đã đổi); trường bắt buộc còn thiếu |
| `prediction` | `price_per_m2`, `total_price`, `price_per_m2_low/high`, `distance_to_center_km`, `district_median_per_m2`, `warnings`; `null` khi chưa dự đoán |
| `answer`, `summary`, `suggestions` | Như chế độ gợi ý |

Lệnh không gọi LLM: `ok` (dự đoán; ở chế độ gợi ý là tìm), `reset`, `bỏ qua`.

### Ví dụ

```bash
curl -s http://localhost:8000/api/v1/chat -H "Content-Type: application/json" \
  -d '{"mode":"prediction","message":"nhà riêng 60m2 Gò Vấp, 3 phòng ngủ"}'
```

PowerShell phải gửi body dạng byte UTF-8, nếu không tiếng Việt bị lỗi 422:

```powershell
$body = @{ mode = "recommendation"; message = "Căn hộ Quận 7 dưới 3 tỷ" } | ConvertTo-Json
$r = Invoke-RestMethod http://localhost:8000/api/v1/chat -Method Post `
  -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body))
$r.listings | Select-Object position, price, area, title
```

## `GET /recommend/map`

| Tham số | Ghi chú |
|---|---|
| `ids` | 1–10 mã tin, cách nhau dấu phẩy; thứ tự là số trên bản đồ |
| `radius_m`, `poi_types` | Mặc định 2000 và cả ba loại |
| `conversation_id` | Để kèm địa điểm có tên đang lọc |

`properties.kind` là `listing`, `poi` hoặc `place`. Tọa độ theo thứ tự `[kinh độ, vĩ độ]`. Tin thiếu tọa độ nằm trong `missing_ids`.

## Lỗi thường gặp

| Hiện tượng | Nguyên nhân |
|---|---|
| 422 | Sai hoặc thiếu trường, `mode` lạ, giá trị ngoài biên |
| 503 "Trợ lý tạm thời không phản hồi" | `OPENAI_API_KEY` sai, hết tiền hoặc mất mạng |
| 503 "Mô hình định giá chưa…" | Prediction Server tắt và chưa có mô hình cục bộ |
| `degraded: true` | Server embedding Kaggle tắt hoặc URL đã đổi |
| Dự đoán dùng "tâm quận" | Thiếu khóa Goong, hết hạn mức, hoặc không tìm ra địa chỉ |
| Mất hội thoại | Server vừa khởi động lại; bắt đầu lại không gửi `conversation_id` |
| Lỗi CORS | Thêm địa chỉ web vào `CORS_ORIGINS` (cách nhau dấu phẩy) |
