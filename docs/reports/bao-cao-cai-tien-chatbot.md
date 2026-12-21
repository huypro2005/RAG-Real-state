# Báo cáo Cải tiến Chatbot (Nhánh `feat/chatbot-improvements`)

**Nhánh triển khai:** `feat/chatbot-improvements` (tách từ `main` tại commit `2d521db`; nhánh `main` giữ nguyên không thay đổi).  
**Phạm vi thay đổi:** 17 file backend (11 sửa, 6 thêm mới) + 9 file frontend + báo cáo này (`docs/reports/bao-cao-cai-tien-chatbot.md`).

---

## 0. Tóm tắt nhanh: Chatbot mới xịn hơn Chatbot cũ ở điểm nào?

1. **Không bị mất hội thoại khi F5 / restart server & không tràn RAM:** Bản cũ chỉ giữ state trong RAM (`dict` không giới hạn); bản mới lưu lịch sử chat xuống PostgreSQL (`chat_sessions`), tự tải lại đầy đủ khi reload trang và giới hạn RAM bằng LRU (`MAX_CONVERSATIONS = 1000`).
2. **Hiểu cả địa chỉ cũ lẫn địa chỉ mới sau sáp nhập:**
   - Ở mode **Dự đoán giá**, nhập chỉ tên phường mới (`Phường An Khánh`) hoặc phường cũ (`Phường Tân Phong`, `Phường Thảo Điền`) không cần ghi quận → bot tự suy ra đúng quận cũ (`Quận 2`, `Quận 7`…) thay vì bị kẹt hỏi lại như bản cũ.
   - Ở mode **Gợi ý**, nhập tên phường cũ (`Phường Thạnh Xuân`, `Phường Thảo Điền`…) → bot vẫn tìm trúng tin và tự chú thích địa chỉ mới tương ứng (`Phường Thới An`, `Phường An Khánh`…). Khi gặp **phường trùng tên cũ và mới** nhưng khác vùng (vd `Phường Phú Mỹ` mà không ghi kèm quận), bot chủ động hỏi xác nhận kèm **2 chip chọn nhanh** trên UI (`Phường Phú Mỹ (Quận 7 cũ – nay là Phường Tân Mỹ)` vs `Phường Phú Mỹ (mới)`); còn nếu ghi kèm quận (`Phường Phú Mỹ Quận 7`) thì đi thẳng vào đúng phường cũ không cần hỏi lại.
3. **Lọc chuẩn pháp lý & số tầng bằng SQL thật, hết hiểu nhầm `"tầng 12"`:** Bản cũ chỉ để vector lo hoặc dễ nhầm `"căn hộ tầng 12"` thành nhà `>= 12 tầng`; bản mới lọc cứng `legal_groups` và `floors_min` ở SQL `WHERE`, đồng thời chặn nhầm đối với căn hộ và câu hỏi thủ tục (`out_of_scope`).
4. **Thông minh hơn với văn nói tự nhiên & từ viết tắt:** `boost_lexical` biết tách từ khóa trong chuỗi dài không dấu phẩy (`hẻm xe hơi nhà mới gần chợ`); `grounding` mở rộng từ đồng nghĩa viết tắt (`thương lượng` ↔ `còn bớt`, `hẻm xe hơi` ↔ `hxh`, `sổ hồng` ↔ `sh`) và gắn cảnh báo tin có bất thường đơn giá/m² (`quality_flags`).
5. **Giao diện chủ động, thao tác 1 click:** Hiện dãy chip `Đang lọc:` cho phép bấm `×` gỡ nhanh từng điều kiện; mỗi thẻ tin có thêm nút **`Chi tiết`**, **`Định giá`** và badge **`+N tin đăng lại tương tự`** để xem các tin trùng đã gộp.

---

## 1. Tổng hợp 4 gói cải tiến đã triển khai

| Gói | Mục tiêu | Thành phần chính |
|---|---|---|
| **Gói 1 — Lưu lịch sử DB & Giới hạn RAM** | Không mất hội thoại khi F5 / restart server; chống tràn RAM | Bảng `chat_sessions` (Alembic `0007_chat_sessions.py`), `ChatSession` (`app/db/models/chat_session.py`), `ChatSessionStore` (`app/services/chat_sessions.py`), API `GET /api/v1/chat/{conversation_id}`, `OrderedDict` LRU giới hạn `MAX_CONVERSATIONS = 1000` (`app/services/recommendation/service.py`), frontend `useChat.ts` tự tải lại lịch sử |
| **Gói 2 — Quy đổi phường cũ ↔ mới liền mạch** | Hiểu địa danh sau sáp nhập lẫn tên phường cũ ở cả 2 chế độ Chat | `AreaResolver` (`app/services/areas.py`) hợp nhất dữ liệu từ `wards_new`, `ward_mappings`, `wards_old`, `districts_old`; tích hợp vào `PredictionChat` (`app/services/prediction/chat.py`) và `HybridSearch.resolve_areas_with_old` (`app/services/recommendation/search.py`, `text_rules.py`, `service.py`) |
| **Gói 3 — Nâng cấp NLU, Lọc cứng & Grounding** | Bắt đúng điều kiện pháp lý/số tầng, tăng điểm từ khóa không dấu phẩy, đồng nghĩa khi giải thích & cảnh báo tin lỗi giá | Lọc SQL `legal_groups` (`so_do_so_hong`: 5.827/7.603 tin) và `floors_min` (`>= 2 tầng`: 3.901/7.603 tin) có bảo vệ tránh nhầm `"tầng 12"` của căn hộ; `boost_lexical` chia token cho chuỗi không dấu phẩy; `_EXCERPT_SYNONYMS` (`thương lượng` ↔ `còn bớt`, `hẻm xe hơi` ↔ `hxh`, `sổ hồng` ↔ `sh`); `ListingHit.quality_flags` |
| **Gói 4 — Nâng cấp UI tương tác Chatbot** | Xem & gỡ nhanh từng bộ lọc, thao tác trực tiếp trên từng thẻ tin | Thanh bộ lọc `Đang lọc:` với nút `×` gỡ từng chip (`ChatPanel.tsx`), nút nhanh `Chi tiết` và `Định giá` + badge tin đăng lại tương tự trên `ListingCard.tsx`, tự đồng bộ & khôi phục qua `useChat.ts` / `api.ts` |

---

## 2. Bằng chứng Before vs After & Kết quả đo đạc thực tế

> Môi trường kiểm thử thực tế trên cơ sở dữ liệu PostgreSQL (`7.603` tin bán thật tại TP.HCM, `as_of = 2026-09-22`, kết hợp OpenAI `gpt-4o-mini`, Goong Geocoding API và mô hình định giá cục bộ `models/price_rf.joblib`).

| Hạng mục | Trước cải tiến (`main`) | Sau cải tiến (`feat/chatbot-improvements`) | Bằng chứng quan sát được |
|---|---|---|---|
| **Khôi phục lịch sử khi F5 / restart server** | Chỉ lưu RAM (`_states` trong bộ nhớ); reload trang mất hội thoại | Lưu bền vững vào bảng PostgreSQL `chat_sessions` qua `ChatSessionStore`; khôi phục qua `GET /api/v1/chat/{cid}` | Trong test DB E2E `test_db_persistence_and_old_ward_search_end_to_end`, xóa sạch `fake.store._states.clear()` rồi hỏi tiếp `"Căn 1 diện tích bao nhiêu?"` → vẫn giữ đúng ngữ cảnh tin 1 (`referenced_ids`) và `GET /api/v1/chat/{cid}` trả đủ **4 tin nhắn** (2 lượt). Khi chạy Live UI và bấm F5 (`page.reload()`), toàn bộ 5 thẻ tin + 5 chip lọc tự khôi phục đầy đủ |
| **Quản lý RAM hội thoại recommendation** | `dict` không giới hạn kích thước | `ConversationStore` dùng `OrderedDict` LRU giới hạn `MAX_CONVERSATIONS = 1000` | Script benchmark tạo **1.200** hội thoại liên tiếp: RAM giữ đúng **1000/1000**, `conv-0` cũ nhất tự động loại (`has('conv-0') == False`), `conv-1199` vẫn giữ |
| **Định giá chỉ ghi phường mới (không ghi quận cũ)** | `district = None` → chatbot bị kẹt, hỏi lại quận/huyện cũ | `AreaResolver` tự suy luận quận cũ + giữ địa chỉ phường mới để Goong geocode | Truy vấn live `POST /api/v1/chat` (`mode=prediction`): `"Định giá nhà riêng 60m2, 3 tầng ở Phường An Khánh"` → `status="ready"`, `fields.district="Quận 2"`, `fields.address="Phường An Khánh"`, bot phản hồi: `"Đã quy đổi địa chỉ mới Phường An Khánh → Quận 2."` (`2171 ms`); gõ `"ok"` → dự đoán **196.24 triệu/m²** (~**11.77 tỷ**, `2.3 km` tới trung tâm, `5672 ms`) |
| **Gợi ý theo tên phường cũ / phường trùng tên mới & cũ** | Chỉ tra `wards_new`; bỏ sót phường cũ (`Thảo Điền`), và nếu trùng tên phường mới (`Phường Phú Mỹ` ngoài 24 quận) thì dừng luôn ra `0 tin` | `HybridSearch.resolve_areas_for_turn` + `RecommendationService` hỗ trợ phường cũ lẫn phát hiện trùng tên mới/cũ (`WardChoice` + `pending_wards`) | `"Phường Thảo Điền"` trả `old_wards=[187, 343]` (`5` tin). Live API với `"Tìm nhà riêng phường Phú Mỹ có sổ hồng từ 2 tầng dưới 9 tỷ"`: Lượt 1 trả `need_clarification` kèm 2 chip `Phường Phú Mỹ (Quận 7 cũ – nay là Phường Tân Mỹ)` & `Phường Phú Mỹ (mới)`; bấm chip 1 ở Lượt 2 giữ nguyên lọc cũ và trả ngay **5 tin** hợp lệ |
| **Lọc pháp lý & số tầng (`legal_groups`, `floors_min`)** | Chỉ để AI mô tả mềm trong vector, không lọc SQL; dễ hiểu nhầm `"tầng 12"` của căn hộ thành `>= 12 tầng` | `MessageRules._correct_legal_and_floors` + SQL `WHERE` lọc trực tiếp (`so_do_so_hong`: 5.827 tin, `floors >= 2`: 3.901 tin); chặn nhầm cho `can_ho` và intent `out_of_scope` | Test đơn vị + live UI `"Nhà riêng ở Quận 7 có sổ hồng từ 2 tầng dưới 7 tỷ"`: ra đúng 5 tin đều là nhà riêng từ 2 tầng có sổ hồng ở Quận 7; đồng thời `"Căn hộ tầng 12 Quận 2"` giữ `floors_min = None`; `"Thủ tục sang tên sổ đỏ cần giấy tờ gì?"` (`out_of_scope`) không tự bật filter pháp lý |
| **Chấm điểm từ khóa không dấu phẩy (`boost_lexical`)** | Chỉ tách theo dấu phẩy nên chuỗi tự nhiên dài như `"hẻm xe hơi nhà mới gần chợ"` không được cộng điểm thành phần | Tách nội dung bỏ từ đệm (`SOFT_FILLER_TOKENS`), cộng `LEXICAL_BOOST * 0.6` (khớp đủ) hoặc `* 0.3` (khớp `>= 60%`) | Với 2 tin ứng viên (`id=1` sim `0.68` không khớp từ khóa vs `id=2` sim `0.65` có đủ `"hẻm xe hơi"`, `"nhà mới"`, `"gần chợ"`): `boost_lexical` đẩy `id=2` lên Top 1 (`0.71 > 0.68`) |
| **Trả lời chi tiết từ khóa viết tắt / đồng nghĩa (`grounding`)** | `_excerpt()` chỉ tìm đúng chuỗi từ trong câu hỏi | `_EXCERPT_SYNONYMS` mở rộng `"thương lượng"` ↔ `"còn bớt"`, `"hẻm xe hơi"` ↔ `"hxh"`, `"sổ hồng"` ↔ `"sh"`, ... | Khi hỏi `"Căn 1 có thương lượng hay hẻm xe hơi không?"` trên mô tả viết tắt `"giá còn bớt lộc..., hxh quay đầu"`, `detail_answer()` trích dẫn chính xác đoạn chứa `"còn bớt lộc ... hxh quay đầu"` |
| **Giao diện bộ lọc chủ động & thao tác nhanh** | Người dùng phải gõ câu lệnh để bỏ điều kiện hoặc hỏi từng căn | Thanh `Đang lọc:` hiển thị từng chip kèm nút `×` xóa; mỗi `ListingCard` có nút `Chi tiết`, `Định giá` và nhóm tin tương tự | Đã kiểm chứng trực tiếp trên trình duyệt tại `http://localhost:5173/`: hiện đủ chip (`Nhà riêng ×`, `1 khu vực ×`, `≤ 7 tỷ ×`, `≥ 2 tầng ×`, `Sổ hồng/sổ đỏ ×`), nút `Chi tiết` / `Định giá` trên từng thẻ; test tay với `"Phường Thạnh Xuân"` truy vấn trúng `[Tin 44313458]` hiển thị song song địa chỉ cũ (`Phường Thạnh Xuân, Quận 12`) và địa chỉ mới (`Phường Thới An, Hồ Chí Minh mới`), trích đúng `"nhà phố hẻm xe hơi, đường Thạnh Xuân 25..."` và không tự bịa thông tin thương lượng khi tin gốc không có |

---

## 3. Kết quả kiểm thử tự động & Kiểm tra chất lượng

Chạy đầy đủ sau lần chỉnh sửa code cuối cùng:

1. **Lint (`ruff check app tests/recommend/unit tests/prediction/unit`):**
   - Kết quả: **`All checks passed!`** (`0` lỗi).
2. **Test mới viết riêng cho 4 gói cải tiến + concurrency cold start (`pytest tests/recommend/unit/test_chatbot_improvements.py tests/prediction/unit/test_ward_mapping.py tests/prediction/unit/test_cold_start.py -v`):**
   - Kết quả: **`12 passed` / `12`** (`0 failed`), bao gồm bài test DB PostgreSQL thực tế, phân giải chip trùng tên cũ/mới và multi-thread cold start.
3. **Bộ regression backend (`pytest -m "not llm"` bỏ 3 file thiếu dữ liệu ĐH/CĐ trong `pois` của volume demo):**
   - Kết quả sau chỉnh sửa cuối cùng: **`625 passed, 0 failed`** (`103` ca `@pytest.mark.llm` bỏ qua theo `-m "not llm"`). (Trên full `pytest -m "not llm"` trước bổ sung test #12 đạt `714 passed, 22 failed` với 22 lỗi chỉ thuộc `test_named_round2.py`, `test_named_text.py`, `test_places.py` do thiếu POI đại học).
4. **Frontend (`npx vitest run` & `npm run build`):**
   - `vitest`: **`42 passed (42)`** (`format.test.ts` 14 tests, `dashboard.test.ts` 28 tests).
   - `tsc --noEmit && vite build`: biên dịch TypeScript và đóng gói production thành công (`110 modules transformed`, `1.07s`).

---

## 4. Hướng dẫn chạy sau khi chuyển sang nhánh `feat/chatbot-improvements`

Khi khởi động lại hệ thống với container PostgreSQL chính (`docker compose up -d` trong `src/web/housing-backend`), chạy migration để đảm bảo bảng `chat_sessions` đã có mặt (volume `housing-backend_pgdata` hiện tại đã được migrate lên `0007`):

```powershell
alembic upgrade head
```

Sau đó khởi động Backend (`uvicorn app.main:app --port 8000`) và Frontend (`npm run dev -- --port 5173`) như bình thường để trải nghiệm toàn bộ 4 gói cải tiến.
