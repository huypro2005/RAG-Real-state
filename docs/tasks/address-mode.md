# Hỏi bằng địa chỉ cũ hoặc địa chỉ mới

Người dùng bật công tắc **Địa chỉ cũ / Địa chỉ mới** rồi chat như bình thường, ở cả hai chế độ Gợi ý và Dự đoán giá.
Mô hình giá chỉ biết 24 quận cũ, nên phường mới được **đổi sang quận cũ rồi mới dự đoán**.

## 1. Số liệu làm căn cứ

- Mapping nguồn (`data/address_data/ward_mappings.csv`): 308 cặp, 273 phường cũ, 102 phường mới. Bảng DB trước đây có 270 cặp, thiếu các phường cũ **bị tách** vì `old_ward_id` UNIQUE.
- 95/102 phường mới thuộc đúng một quận cũ. Bảy phường trải nhiều quận: Bình Hưng Hòa, Bình Phú, Bình Đông, Bình Hưng, Tân Nhựt, Tân Tạo, Tân Vĩnh Lộc.
- Mapping ghi gộp "Thành phố Thủ Đức"; mô hình và tin đăng tách Quận 2, Quận 9, Thủ Đức.
- 738 tin bị đảo hai dòng địa chỉ: `new_address` là "Quận Phú Nhuận, Hồ Chí Minh **cũ**", phường mới nằm ở `old_ward`.
- Goong v2 với `has_deprecated_administrative_unit=true` trả cả phường mới và phường cũ. Chỉ có tên đường thì điểm trả về không đủ để kết luận quận.

## 2. Cách hiểu tên khu vực

`address_mode: "old" | "new"`, không gửi là `"old"`. LLM không biết tới công tắc: LLM chép tên, code phân loại bằng một hàm chung cho cả hai chế độ chat.

| Người dùng nói | Chế độ cũ | Chế độ mới |
|---|---|---|
| "Quận Tân Bình", "Q7", "TP Thủ Đức" | quận cũ | quận cũ |
| "Tân Bình" trần (12 tên trùng quận cũ) | quận cũ | phường mới |
| "phường Tân Bình", "p. Bến Thành", "xã Nhà Bè" | phường cũ; không có thì phường mới | phường mới; không có thì phường cũ |
| "phường 14", "P14", "thị trấn Nhà Bè" | phường cũ | phường cũ |

Quy tắc, theo thứ tự ưu tiên:

- **R1** Chữ "(mới)", "(cũ)", "địa chỉ mới", "địa chỉ cũ" trong câu thắng công tắc.
- **R2** Phường có quận đi kèm: chọn cách hiểu mà phường thuộc quận đó; cả hai đúng thì theo công tắc; không cách nào đúng thì hỏi lại.
  "Thủ Đức" đi kèm phường được coi là Quận 2 + Quận 9 + Thủ Đức.
- **R3** Phường ghép với quận đứng ngay sau; danh sách số ("phường 12, 14 quận 10") dùng chung quận đó. Quận còn lại là khu vực riêng.
- **R4** Tên trần chỉ là phường khi thuộc 12 tên trùng quận cũ, hoặc LLM đã trích làm khu vực **và** tên có trong câu. Code không tự quét tên trần khác ("bạn có căn" không phải Bàn Cờ).
  Bỏ qua tên đứng sau đường, chợ, trường, bệnh viện, sân bay, chung cư, dự án.
- **R5** "Sài Gòn" trần luôn là thành phố; chỉ "phường Sài Gòn" là phường. "TP/thành phố/quận X" đọc từ câu gốc là cấp quận.
- **R6** So tên có dấu trước, không dấu sau; không dấu mà vẫn trùng ("Tân Quy"/"Tân Quý") thì hỏi.
- **R7** Tên không có trong câu mới nhất thì bỏ qua. State giữ ID, đổi công tắc không phân loại lại điều kiện đang có.

## 3. Dữ liệu

- **D1** CSV 308 cặp; nguồn và giấy phép ghi trong `data/address_data/readme.md`.
- **D2** Migration `0007`: UNIQUE `(old_ward_id, new_ward_id)` thay cho UNIQUE `old_ward_id`. Downgrade giữ dòng `id` nhỏ nhất của mỗi phường cũ. Model `WardMapping` đổi theo.
- **D3** `seed_address.py` đọc CSV thay cho dump MySQL; không khớp đủ 308 cặp thì dừng với lỗi. Sau khi chạy `0007` phải chạy lại script này.
- **D4** Tin bị đảo (`new_address` kết thúc bằng "cũ"): `new_ward` ← `old_ward`, `old_ward` ← NULL, hoán đổi `new_address` và `old_address` nguyên văn, `new_city` ← "Hồ Chí Minh".
  Cùng quy tắc ở `listing_cleaner.py` và migration `0008` (rồi nối lại ID). Dấu hiệu để downgrade: `old_address` kết thúc bằng "cũ".

## 4. Backend

### 4.1 Danh mục dùng chung: `app/services/address.py`; đọc tên khu vực trong câu: `area_text.py`

`AddressBook` chứa dữ liệu bất biến, phương thức thuần, không gọi mạng. Nạp từ DB ở lần dùng đầu; DB lỗi thì thử lại lượt sau.

- Phường mới: `id`, tên, tên các quận cũ (theo `ward_mappings`, quận nhiều tin nhất trước), tâm tọa độ từ tin đăng. Chỉ gồm phường có trong mapping.
- Phường cũ: `ids` (phường dưới "Thủ Đức" trùng tên ở Quận 2/9 là một phường, gộp ID), tên, quận.
- Thay hẳn `resolve_areas`, `known_areas`, `area_names` trong `recommendation/search.py`; không để hai bộ tra tên song song.
- Quận trả về bằng **tên**; module dự đoán tự đổi sang mã mô hình 0–23 (khác `districts_old.id`).
- Không có phường nào nhiều quận thì ghi cảnh báo "chưa chạy lại seed_address.py".

### 4.2 Chat gợi ý

- **G1** `ChatRequest`, `ModeChatRequest` có `address_mode`, lưu vào state mỗi lượt.
- **G2** LLM trả `ward_names` (thay `new_ward_names`), gồm cả phường đánh số; `ClearableField` gộp các trường khu vực thành `areas`.
- **G3** Điều kiện có thêm `old_ward_ids`. Quận cũ và phường cũ là **hoặc**; quận chỉ dùng để xác định phường thì không lọc riêng. Phường mới cùng quận cũ vẫn là **và**.
- **G4** Phường cũ ở nhiều quận: dùng quận đang lọc nếu quận đó chứa phường; không thì áp các điều kiện khác, hỏi quận kèm chip.
  Lượt sau đáp "Quận 10" là hiểu tiếp; đáp quận không chứa phường thì bỏ phường chờ, coi là khu vực mới. Mỗi lượt một câu chờ, hỏi khu vực trước địa điểm.
- **G5** Xóa khu vực, nới khu vực, kiểm tra thiếu khu vực, ngữ cảnh LLM (không lộ ID) đều tính `old_ward_ids`. Tên hiển thị: "Phường 14, Quận 10".
- **G6** Câu trả lời đưa địa chỉ của chế độ lúc gửi lên trước, vẫn hiện cả hai địa chỉ.
- **G7** Tìm địa điểm có tên dùng quận cũ của khu vực trong **lượt này** (suy từ phường), không có mới dùng khu vực cũ của hội thoại.

### 4.3 Chat dự đoán giá

Phường → quận cũ, theo thứ tự:

1. Một quận ứng viên (phường mới hoặc phường cũ): dùng luôn.
2. Phường mới nhiều quận và địa chỉ có số nhà: hỏi Goong; chỉ nhận khi phường mới Goong trả trùng phường đang hỏi và cặp (phường cũ, phường mới) có trong mapping.
3. Còn lại: hỏi "Phường Bình Phú gồm một phần Quận 6 và Quận 8 cũ. Nhà bạn thuộc quận nào?", kèm chip quận và "Không biết".
   "Không biết" thì dùng quận nhiều tin nhất và ghi rõ trong câu trả lời là giả định.

- **P1** Nhận phường bằng hàm chung ở mục 2, trong cả hai chế độ; state giữ phường cùng quận đã đổi.
- **P2** Tọa độ của phường mới: Goong với "địa chỉ, Phường X, Hồ Chí Minh", chỉ nhận khi phường mới trả về trùng; không thì tâm phường (`ward_centroid`), rồi tâm quận. Dùng chung một lời gọi với bước 2.
- **P3** Câu trả lời nói rõ: "Phường Bình Trưng (mới) thuộc Quận 2 cũ nên mình dự đoán theo Quận 2."
- **P4** Đổi phường hoặc quận thì bỏ phường/quận không còn đúng và dự đoán lại, kể cả khi hai phường cùng quận.
- **P5** "Phường Tân Phú, Quận 7" không bị hiểu là hai quận.
- **P6** Goong lỗi hoặc thiếu khóa thì xuống bước 3 hoặc tâm phường, không trả lỗi 500.
- **P7** Số nhà là số (kể cả "123/4", "12A") đứng trước tên đường; số sau "đường số", "hẻm", "phường", "quận" không tính. Địa chỉ giữ nguyên văn, chỉ bỏ cụm phường/quận ("123 An Dương Vương" không mất chữ "Dương"); prompt yêu cầu chép cả số nhà.
- **P8** So sánh hai phường: đổi sang quận rồi so; cùng quận thì nói là mô hình không tách được.

## 5. Frontend

- **F1** Công tắc hai nút "Địa chỉ cũ | Địa chỉ mới" trong `ChatPanel`, dùng chung cho hai chế độ chat, nhớ trong `localStorage`, dùng được bằng bàn phím.
- **F2** `sendChat`, `sendPrediction` gửi `address_mode`. Đổi công tắc không xóa hội thoại.
- **F3** Câu mẫu và lời giới thiệu theo chế độ địa chỉ. Thẻ tin đưa địa chỉ của công tắc hiện tại lên trước, vẫn hiện cả hai. Mock nhận `address_mode`.

## 6. Nghiệm thu

- **T1** Unit test cho từng dòng bảng mục 2 và từng mã R, G, P; không gọi OpenAI/Goong thật.
- **T2** 102 phường mới đều ra ít nhất một quận; đúng 7 phường ra nhiều quận; phường của Quận 2/9 không ra "Thủ Đức".
- **T3** Test và kịch bản cũ chỉ đổi kỳ vọng khi bảng mục 2 đổi nghĩa, và phải liệt kê (vd. "phường An Khánh" không gửi chế độ nay là phường cũ).
- **T4** Migration chạy lên, xuống, lên lại được trên DB tạm; `alembic check` không lệch. Không đụng DB `housing`.

Không làm: form Định giá, train lại mô hình, sửa 269 tin Quận 2/9 đang ghi nhãn Thủ Đức.
