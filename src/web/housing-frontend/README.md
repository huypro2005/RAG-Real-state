# housing-frontend

Giao diện DEMO cho chatbot gợi ý bất động sản TP.HCM: khung chat (trái), thẻ Top 5, bản đồ Leaflet (phải).
React 18 + TypeScript + Vite, CSS thuần. Hợp đồng API: [docs/api.md](../../../docs/api.md).

## Chọn mock hay backend thật: biến VITE_API_URL

Mặc định `http://localhost:8000` (backend thật, đã bật CORS cho :5173). Đặt trong `.env` của frontend (`src/web/housing-frontend/.env`).

PowerShell, tại `src\web\housing-frontend`:

```powershell
# Backend thật: bật DB, Prediction Server, backend theo README gốc (bước 8), rồi:
npm install          # lần đầu
npm run dev          # http://localhost:5173

# Mock (không cần backend): đặt VITE_API_URL=http://localhost:8001 trong .env, rồi
$env:PORT = '8001'; npm run mock     # cửa sổ 1, giữ chạy
npm run dev                          # cửa sổ 2
```

Nút "Gợi ý | Dự đoán giá" đổi mode. Gợi ý: `POST /api/v1/recommend/chat`, `/recommend/map`, `/recommend/reset`.
Dự đoán giá: `POST /api/v1/chat` (mode `prediction`) và `POST /api/v1/reset`.
Mode gợi ý hỏi thêm điều kiện (trạng thái `collecting`/`ready`, kèm chip) và chỉ trả tin khi người dùng nhắn "ok" hoặc bấm "Tìm ngay".
Công tắc "Địa chỉ cũ | Địa chỉ mới" dùng chung cho hai mode, nhớ trong `localStorage`, gửi kèm mỗi lượt qua `address_mode` (`old`/`new`).
Thẻ định giá hiện các trường đã biết/còn thiếu, giá ước tính, khoảng tham khảo (từ `price_per_m2_low/high`), trung vị quận và cảnh báo; trạng thái `ready` có nút "Dự đoán giá ngay" (gửi "ok").
Bản đồ: bấm thẻ ⇒ bay tới marker; bấm marker ⇒ chọn và cuộn tới thẻ; bấm thẻ của lượt cũ ⇒ bản đồ đổi về bộ tin của lượt đó.
Câu thử với mock: "Căn hộ Quận 7 dưới 3 tỷ" rồi "ok", "Căn hộ Quận 7, tìm luôn", "Mình muốn mua nhà", "so sánh căn 1 và 3", "tin hiếm", "degraded, tìm luôn", "thuê"; mode giá: "Nhà 60m2 Gò Vấp"; địa chỉ mới: "Nhà riêng 60m2 phường Bình Trưng".

## Biến môi trường (xem `.env.example`)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `VITE_API_URL` | `http://localhost:8000` | Gốc của API (backend thật hoặc mock) |
| `VITE_GOONG_MAPTILES_KEY` | trống | Key map tiles Goong cho frontend. Trống = OpenStreetMap (tile.openstreetmap.de). Không dùng `GOONG_API_KEY` của backend |

## Lệnh khác

`npm run build` (tsc strict + vite build), `npm test` (Vitest cho `src/format.ts`).

## Dashboard mô hình

Tab "Dashboard mô hình" (cạnh "Chat") gọi `GET /api/v1/dashboard/models` và `GET /api/v1/dashboard/models/{id}`
(spec `docs/tasks/model-dashboard.md`). Mock có sẵn 7 phiên bản mẫu (bản #3 đang chạy, #4 thiếu charts, #5 lỗi,
#6 đang train, #7 bỏ qua). `MOCK_DASHBOARD=down|empty npm run mock` giả lập server mô hình tắt / chưa có phiên bản.
Biểu đồ vẽ bằng SVG/HTML thuần theo skill dataviz; phần tính toán nằm ở `src/dashboard.ts` (có test).
Giao diện sáng/tối theo hệ điều hành, nút ở góc phải thanh trên để ghi đè.
