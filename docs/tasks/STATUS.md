# Trạng thái dự án

Cập nhật 20/12/2026. Chỉ ghi hiện trạng và việc tiếp theo; lịch sử xem `git log -- docs/tasks/STATUS.md`.

## Đã có

| Phần | Trạng thái |
|---|---|
| Database địa chỉ, tin, POI | Migration `0008`. `housing_dev` có 19.686 tin (6.597 còn hạn, mới nhất đăng 15/12/2026), đủ embedding và phường mới; mapping 308 cặp |
| Pipeline | CLI và giao diện web (8200) |
| Chat gợi ý | Đạt 50 kịch bản hội thoại ([hybrid-search.md](hybrid-search.md)) |
| Chat thông minh | Đạt ([chat-intelligence.md](chat-intelligence.md)) |
| Địa điểm có tên | Vòng chấm cuối còn lỗi N6; đã sửa và có test, **chưa chấm lại** ([named-places.md](named-places.md)) |
| Dự đoán giá | Prediction Server chạy run 9: ExtraTrees tinh chỉnh, 11 cột ([báo cáo](../reports/bao-cao-mo-hinh-du-doan-gia.md)). R² log 0,838, MAE 31,1 triệu/m², MAPE 22,8% |
| Giao diện | Chat, Định giá, Dashboard mô hình |
| Chạy bằng Docker | Một lệnh `docker compose up` |

## Việc tiếp theo

1. Commit phần đang dở trên nhánh `feat/valuation-form-pipeline-ui`.
2. Đã chấm với OpenAI và Goong thật ngày 20/12/2026: gợi ý 174/174 lượt, luồng "ok" 141/142 lượt, dự đoán giá 19/20 ca và 111/111 lượt, phường mới 19/19 ca. Bộ gợi ý chấm với `LISTING_EXPIRY_ENABLED=true`.
3. Crawler chạy định kỳ, cập nhật tin hết hạn/đổi giá (hiện chạy tay).
4. Đổi khóa OpenAI và Goong (từng bị dán vào hội thoại).
5. Trước khi nộp: chạy lại 50 kịch bản và 20 ca định giá với dịch vụ thật để có số liệu chốt.

## Lỗi và giới hạn đã biết

- `scripts/import_universities.py` cần `poi_master.csv`, file này không còn trong repo. Trường ĐH/CĐ đã nằm trong `housing_dev` và bản backup.
- Chưa có cách nạp POI từ CSV khi không có DB `housing` cũ ([chi tiết](../guides/setup-docker-postgres.md#4b-dựng-từ-đầu)).
- Trạng thái hội thoại nằm trong bộ nhớ: khởi động lại là mất, không chạy nhiều worker. Chat gợi ý chưa giới hạn số hội thoại.
- DB `housing` và bản dump cũ có thể còn tin bị đảo hai dòng địa chỉ: nạp lại bằng `migrate_legacy_data.py` thì hạ rồi nâng migration `0008`.
- 269 tin ở phường của Quận 2/9 đang ghi quận là Thủ Đức: gây nhiễu nhẹ khi train mô hình giá.
- `address_data/ward_mappings.sql` và `ward_mappings_unmatched.json` không còn được dùng, có thể xóa.
- API không có đăng nhập và giới hạn tần suất.
- Chat gợi ý: "chủ nhà có thương lượng không?" mà không nói căn nào thì hệ thống tìm lại thay vì hỏi lại; "3tr8" đứng riêng bị hiểu là 380 triệu.

## Quyết định còn hiệu lực

- Giá xấp xỉ ("tầm/khoảng X") = từ 0,8X đến 1,05X. "Dưới/tối đa/có X" chỉ đặt giá tối đa.
- Quy tắc tất định (reset, "căn thứ N", "rẻ hơn", từ chối…) nằm trong code; LLM chỉ đề xuất.
- Kịch bản kiểm thử cố định ngày `as_of = 2026-09-22`.
- Dữ liệu cũ, chưa crawl mới: đặt `LISTING_EXPIRY_ENABLED=false` trong `.env` của backend để không lọc tin hết hạn.
- Test gọi OpenAI/Goong thật tốn tiền: đặt ngân sách số lượt trước khi chạy.
