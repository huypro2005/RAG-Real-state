# Báo cáo Tổng kết Cải tiến Chatbot Bất động sản TP.HCM

**Nhánh Git triển khai:** `feat/chatbot-improvements` (tách từ `main` tại `2d521db`; nhánh `main` giữ nguyên không thay đổi).  
**Phạm vi thay đổi:** Hệ thống Backend (FastAPI / SQLAlchemy / PostgreSQL + PostGIS), Alembic Migration `0007_chat_sessions`, Frontend (React + TypeScript), cùng bộ kiểm thử tự động & E2E thực tế trên **7.603 tin bán** tại TP.HCM (`as_of = 2026-09-22`).

---

## 1. Đặt vấn đề: Hạn chế của Chatbot cũ (`main`)

Trước khi nâng cấp, cả 2 chế độ **Gợi ý nhà (`recommendation`)** và **Dự đoán giá (`prediction`)** tồn tại 5 điểm nghẽn lớn ảnh hưởng trực tiếp tới trải nghiệm sử dụng và độ tin cậy:

1. **Mất hội thoại khi tải lại trang / restart server & không giới hạn RAM:**
   - Trạng thái hội thoại (`_states`) chỉ lưu tạm trong RAM bằng `dict` thuần không có ngưỡng trần.
   - Bấm **F5** trên trình duyệt hoặc khởi động lại server là mất trắng toàn bộ cuộc trò chuyện; chạy dài ngày tích tụ phiên chat làm RAM phình dần không kiểm soát.
2. **Đứt gãy giữa địa chỉ cũ và địa chỉ mới sau sáp nhập:**
   - **Mode Dự đoán giá:** Mô hình Random Forest huấn luyện trên 24 quận/huyện cũ, nhưng khi người dùng chỉ nhập tên **phường mới** (vd `"Phường An Khánh"`) hoặc **phường cũ** (vd `"Phường Tân Phong"`) mà quên ghi quận, `district` bị trống (`None`) khiến bot bị kẹt và hỏi ngược lại quận.
   - **Mode Gợi ý:** Chỉ tra danh mục `wards_new` nên bỏ sót tên phường cũ; các phường cũ trùng tên với phường mới ở vùng khác (như `Phường Phú Mỹ` ở Quận 7 cũ vs `Phường Phú Mỹ` mới) hoặc bị lệch bản đồ `ward_mappings` giữa `Quận 2`/`Quận 9` với `Thủ Đức` (như `Phường Thảo Điền`) dễ trả về `0 tin`.
3. **Thiếu bộ lọc SQL cho pháp lý & số tầng, dễ hiểu nhầm `"tầng 12"`:**
   - Yêu cầu `"sổ hồng / sổ đỏ"` hay `"từ 2 tầng"` trước đây chỉ dựa vào độ tương đồng vector ngữ nghĩa, không lọc cứng trong `WHERE` SQL nên vẫn có nguy cơ lọt tin sai điều kiện.
   - Khi khách tìm `"căn hộ tầng 12"`, NLU dễ hiểu nhầm `"tầng 12"` thành nhà có `>= 12 tầng`.
4. **Hạn chế khi gặp văn nói tự nhiên & từ viết tắt trong tin rao:**
   - `boost_lexical` chỉ tách cụm theo dấu phẩy nên chuỗi tự nhiên không dấu phẩy (vd `"hẻm xe hơi nhà mới gần chợ"`) không được cộng điểm từ khóa thành phần.
   - Cơ chế trích dẫn chi tiết (`grounding`) chỉ tìm khớp nguyên văn từ khóa trong câu hỏi, dễ bỏ sót các mô tả viết tắt phổ biến (`"còn bớt"`, `"hxh"`, `"sh"` thay vì `"thương lượng"`, `"hẻm xe hơi"`, `"sổ hồng"`), đồng thời chưa surfacing cảnh báo các tin bị lệch đơn giá/m² (`quality_flags`).
5. **Giao diện chat thụ động:**
   - Chưa hiển thị dãy điều kiện đang áp để người dùng xem và bấm gỡ nhanh; muốn hỏi chi tiết hay định giá lại căn vừa gợi ý đều phải tự gõ câu chat thủ công.

---

## 2. Kiến trúc & 5 giải pháp nâng cấp trên Chatbot mới

| STT | Hạng mục nâng cấp | Giải pháp kỹ thuật đã triển khai | Thành phần mã nguồn chính |
|---|---|---|---|
| **1** | **Lưu bền vững PostgreSQL & Giới hạn RAM (Cache 2 tầng)** | - **Tầng RAM:** Đổi `ConversationStore` sang `OrderedDict` chạy thuật toán **LRU** giới hạn trần `MAX_CONVERSATIONS = 1000` (phiên mới dùng đẩy xuống cuối, vượt 1.000 tự loại phiên lâu nhất $O(1)$).<br>- **Tầng DB:** Thêm bảng `chat_sessions` (`ChatSession`, `ChatSessionStore`) lưu song song `state_json` và lịch sử `messages` sau mỗi lượt.<br>- **Phục hồi tự động:** Khi F5 (`GET /api/v1/chat/{conversation_id}`) hoặc khi phiên bị đẩy khỏi RAM quay lại (`not store.has(id)`), backend nạp lại `state_json` từ PostgreSQL lên RAM và chạy tiếp liền mạch. | `0007_chat_sessions.py`, `app/db/models/chat_session.py`, `app/services/chat_sessions.py`, `app/api/v1/routes.py`, `recommendation/service.py`, `housing-frontend/src/useChat.ts` |
| **2** | **Quy đổi địa giới cũ ↔ mới & Chọn nhanh khi trùng tên** | - Xây `AreaResolver` nạp và hợp nhất dữ liệu từ `wards_new`, `ward_mappings`, `wards_old`, `districts_old` (kể cả ghép mapping giữa `Quận 2`/`Quận 9` và `Thủ Đức`).<br>- **PredictionChat:** Chỉ cần nêu phường mới hoặc phường cũ duy nhất (không cần ghi quận) vẫn tự suy luận ra `district_code` & `district` cho mô hình và giữ tên phường cho Goong geocode.<br>- **HybridSearch & Service:** Mở rộng tra cứu phường cũ kèm ghi chú sang phường mới; đặc biệt khi tên phường **trùng giữa địa chỉ mới và cũ khác vùng** mà câu hỏi chưa kèm quận (vd `Phường Phú Mỹ`), giữ nguyên toàn bộ bộ lọc lượt 1 và trả về `status="need_clarification"` kèm **2 chip chọn nhanh** trên UI (`Phường Phú Mỹ (Quận 7 cũ – nay là Phường Tân Mỹ)` vs `Phường Phú Mỹ (mới)`). | `app/services/areas.py`, `prediction/chat.py`, `recommendation/schemas.py` (`WardChoice`, `pending_wards`), `recommendation/search.py` (`resolve_areas_for_turn`), `recommendation/service.py` (`_pick_ward`), `recommendation/text_rules.py` |
| **3** | **Lọc cứng SQL Pháp lý & Số tầng + Chống hiểu nhầm** | - Bổ sung `legal_groups` (`so_do_so_hong`, `hop_dong_mua_ban`, `dang_cho_so`) và `floors_min` vào `SearchConstraints`, sinh mệnh đề `WHERE` SQL trực tiếp trên bảng `listings`.<br>- `MessageRules._correct_legal_and_floors` kiểm tra chéo: không áp `floors_min` cho căn hộ (`can_ho`, tránh nhầm `"tầng 12"`), không áp bộ lọc pháp lý khi intent là hỏi thủ tục (`out_of_scope`), đồng thời hỗ trợ nới/xóa qua `"bỏ giới hạn giá"`, `"bỏ sở thích mềm"`. | `recommendation/schemas.py`, `recommendation/interpreter.py`, `recommendation/text_rules.py`, `recommendation/search.py`, `recommendation/writer.py` |
| **4** | **Nâng hạng không dấu phẩy, đồng nghĩa & cảnh báo tin** | - `boost_lexical` tách từ khóa nội dung (lọc bỏ `SOFT_FILLER_TOKENS`), cộng điểm thành phần `LEXICAL_BOOST * 0.6` (khớp đủ từ khóa) hoặc `* 0.3` (khớp `>= 60%`) ngay cả khi khách viết liền không dấu phẩy.<br>- `_EXCERPT_SYNONYMS` trong `grounding.py` mở rộng `"thương lượng"` ↔ `"còn bớt"`, `"hẻm xe hơi"` ↔ `"hxh"`, `"sổ hồng"` ↔ `"sh"`… đồng thời không tự bịa nếu tin gốc không đề cập.<br>- Gắn `quality_flags` vào `ListingHit` và hiển thị cảnh báo bất thường đơn giá/m² trong `writer.py` và UI. | `recommendation/search.py` (`boost_lexical`), `recommendation/grounding.py` (`_EXCERPT_SYNONYMS`), `recommendation/writer.py`, `housing-frontend/src/format.ts` |
| **5** | **Giao diện tương tác trực quan (`ChatPanel` & `ListingCard`)** | - Thanh **`Đang lọc:`** hiển thị đầy đủ các chip đang áp (`Loại`, `Khu vực`, `Giá`, `Diện tích`, `Phòng ngủ`, `Tầng`, `Pháp lý`, `Tiện ích`, `Ưu tiên`) kèm nút **`×`** để gỡ 1 click.<br>- Mỗi thẻ tin có thêm nút **`Chi tiết`**, **`Định giá`** và nút mở rộng **`+N tin đăng lại tương tự`**. | `ChatPanel.tsx`, `ListingCard.tsx`, `MessageBubble.tsx`, `api.ts`, `styles.css` |

---

## 3. So sánh trực quan Chat Cũ vs Chat Mới (kèm ví dụ thực tế)

| Tình huống / Câu người dùng nhập | Hành vi Chat Cũ (`main`) | Hành vi Chat Mới (`feat/chatbot-improvements`) |
|---|---|---|
| **1. F5 / Restart giữa cuộc trò chuyện**<br>*Ví dụ:* Vừa tìm được 5 căn ở Quận 7 → bấm **F5** rồi hỏi `"Căn 1 diện tích bao nhiêu?"` | Khung chat **trắng tinh**, mất hết 5 thẻ nhà và bộ nhớ hội thoại; hỏi `"Căn 1"` không biết là tin nào. | Toàn bộ lịch sử chat, **5 thẻ nhà**, bản đồ và chip **`Đang lọc:`** tự khôi phục từ `chat_sessions`. Hỏi `"Căn 1..."` trả lời đúng ngay tin số 1. |
| **2. Định giá chỉ ghi phường mới (quên ghi quận cũ)**<br>*Ví dụ:* `"Định giá nhà riêng 60m2, 3 tầng ở Phường An Khánh"` | `district = None` → bot **bị kẹt**, hỏi lại: *"Bất động sản nằm ở quận/huyện nào của TP.HCM?"* | Tự suy luận **`"Đã quy đổi địa chỉ mới Phường An Khánh → Quận 2."`**, điền sẵn `Quận/huyện: Quận 2`; bấm **`Dự đoán giá ngay`** ra kết quả **196.24 triệu/m²** (**11.77 tỷ**). |
| **3. Tìm nhà bằng tên phường cũ đã đổi tên**<br>*Ví dụ:* `"Tìm nhà riêng phường Thạnh Xuân có sổ hồng từ 2 tầng dưới 9 tỷ hẻm xe hơi thoáng mát"` | Không khớp được vào `wards_new` (tên mới là `Phường Thới An`), dễ trả `0 tin` hoặc tìm sai khu vực. | Tự nhận diện `Phường Thạnh Xuân (Quận 12 cũ)` → trả về **5 tin hợp lệ** (vd `[Tin 44313458]`), hiển thị song song địa chỉ cũ và **`địa chỉ mới: Phường Thới An`**. |
| **4. Phường trùng tên giữa địa chỉ mới và cũ**<br>*Ví dụ:* `"Tìm nhà riêng phường Phú Mỹ có sổ hồng từ 2 tầng dưới 9 tỷ"` (không ghi Quận) | Khớp cứng vào `Phường Phú Mỹ` mới (vùng sáp nhập ngoài 24 quận cũ) → trả `0 tin`. | Nhận diện trùng tên, giữ nguyên toàn bộ lọc (`Nhà riêng`, `≤ 9 tỷ`, `≥ 2 tầng`, `Sổ hồng`), hiện **2 chip chọn nhanh**: `Phường Phú Mỹ (Quận 7 cũ – nay là Phường Tân Mỹ)` & `Phường Phú Mỹ (mới)`. Bấm chip 1 trả ngay **5 tin** hợp lệ. *(Nếu ghi sẵn `"Quận 7"` từ đầu thì đi thẳng không hỏi lại).* |
| **5. Lọc cứng Pháp lý & Số tầng bằng SQL**<br>*Ví dụ:* `"Nhà riêng Quận 7 có sổ hồng từ 2 tầng dưới 7 tỷ"` | Chỉ nhờ vector tìm mờ theo ngữ nghĩa, không lọc `WHERE` SQL → có thể lọt tin thiếu tầng hoặc chưa có sổ. | Lọc SQL trực tiếp trên `legal_group = 'so_do_so_hong'` (**5.827/7.603 tin**) và `floors >= 2` (**3.901/7.603 tin**), đảm bảo 100% kết quả đúng điều kiện. |
| **6. Tránh bẫy `"tầng 12"` của căn hộ chung cư**<br>*Ví dụ:* `"Tìm căn hộ tầng 12 ở Phường Sơn Kỳ dưới 6 tỷ"` | Dễ hiểu nhầm `"tầng 12"` thành yêu cầu **`>= 12 tầng`**. | Phát hiện loại `can_ho`, tự động giữ `floors_min = None` và tìm đúng căn hộ tại Phường Tân Sơn Nhì mới. |
| **7. Văn nói không dấu phẩy & mô tả viết tắt**<br>*Ví dụ:* Hỏi `"Căn 1 có thương lượng hay hẻm xe hơi không?"` trên mô tả viết `"còn bớt, hxh"` | Chuỗi không dấu phẩy không được cộng điểm từ khóa; hàm trích dẫn bỏ sót `"còn bớt"`, `"hxh"`. | `boost_lexical` cộng điểm theo từ khóa thành phần; `_EXCERPT_SYNONYMS` trích trúng đoạn viết tắt (và báo trung thực nếu tin gốc không có mục thương lượng). |
| **8. Điều chỉnh lọc & định giá nhanh**<br>*Ví dụ:* Muốn bỏ điều kiện sổ hồng hoặc hỏi nhanh căn số 1 | Phải tự gõ lại nguyên câu dài bằng tay. | Thanh **`Đang lọc:`** bấm **`×`** để gỡ từng điều kiện; mỗi thẻ nhà có sẵn nút **`Chi tiết`**, **`Định giá`** và `+N tin đăng lại tương tự`. |

---

## 4. Bằng chứng thực nghiệm & Kết quả kiểm thử

### 4.1. Kiểm thử tự động (sau lần chỉnh sửa mã nguồn cuối cùng)

| Hạng mục kiểm thử | Lệnh / Phạm vi | Kết quả quan sát thực tế |
|---|---|---|
| **Lint chất lượng code Backend** | `ruff check app tests/recommend/unit tests/prediction/unit` | **`All checks passed!`** (`0` lỗi chuẩn PEP8 / SIM / E501 / F402) |
| **Test đơn vị & DB mới cho các gói cải tiến** | `pytest tests/recommend/unit/test_chatbot_improvements.py tests/prediction/unit/test_ward_mapping.py tests/prediction/unit/test_cold_start.py -v` | **`12 passed / 12`** (`0 failed`) — bao gồm DB persistence, LRU `1000`, `Phường Thảo Điền`, `Phường Phú Mỹ` 2 chip & scoped Quận 7, `Phường An Khánh`, multi-thread cold start |
| **Bộ regression Backend** | `pytest -m "not llm" -q` *(loại 3 file test POI ĐH/CĐ `test_named_round2.py`, `test_named_text.py`, `test_places.py` do volume DB demo thiếu dữ liệu trường đại học)* | **`625 passed, 0 failed`** (`103` ca `@pytest.mark.llm` được bỏ qua theo cờ `-m "not llm"`). *(Trên full `pytest -m "not llm"` trước khi thêm test #12 đạt `714 passed, 22 failed` với toàn bộ 22 lỗi chỉ nằm trong 3 file thiếu POI ĐH ở baseline)* |
| **Unit test & Build Frontend** | `npx vitest run` & `npm run build` (`tsc --noEmit && vite build`) | **`42 passed (42)`** (`format.test.ts`: 14, `dashboard.test.ts`: 28); biên dịch production thành công (`110 modules transformed`, `1.07s`) |

### 4.2. Đo đạc trực tiếp trên dữ liệu thật & Live E2E (`7.603` tin PostgreSQL + UI `:5173`)

1. **Giới hạn RAM & Persistence DB:**
   - Benchmark giả lập **1.200** hội thoại liên tiếp trên `ConversationStore`: bộ nhớ giữ đúng trần **`1000/1000`**, `conv-0` bị đẩy khỏi RAM (`has('conv-0') == False`), `conv-1199` được giữ lại.
   - E2E xóa sạch cache RAM (`fake.store._states.clear()`) rồi hỏi tiếp `"Căn 1 diện tích bao nhiêu?"` → hệ thống nạp lại từ PostgreSQL giữ đúng `referenced_ids`, `GET /api/v1/chat/{cid}` trả đủ **4 tin nhắn**.
   - Test tay trên trình duyệt `http://localhost:5173/` bấm **F5**: toàn bộ tin nhắn, **5 thẻ tin** Quận 7, ghim bản đồ và **5 chip lọc** tự khôi phục đầy đủ.
2. **Quy đổi địa giới cũ ↔ mới & Chọn nhanh trùng tên (Live HTTP API & UI):**
   - **Mode Dự đoán giá (`Phường An Khánh`):** Lượt 1 (`"Định giá nhà riêng 60m2, 3 tầng ở Phường An Khánh"`) → `status="ready"`, `fields.district="Quận 2"`, `fields.address="Phường An Khánh"` (`2171 ms`). Lượt 2 (`"ok"`) → dự đoán **196.24 triệu/m²** (**11.77 tỷ**, `2` trường học 1km, `173` trường 3km, cách trung tâm `2.3 km`, `5672 ms`), `GET /api/v1/chat/{cid}?mode=prediction` lưu đủ `4` tin nhắn.
   - **Mode Gợi ý (`Phường Thảo Điền`):** `resolve_areas_with_old` hợp nhất mapping `old_wards=[187, 343]` kèm ghi chú `"Đã nhận diện Phường Thảo Điền (Quận 2 – thuộc Phường An Khánh mới)."`, truy vấn được **5 tin** hợp lệ.
   - **Mode Gợi ý (`Phường Thạnh Xuân` — test tay UI):** Tìm `"Tìm nhà riêng phường Thạnh Xuân có sổ hồng từ 2 tầng dưới 9 tỷ hẻm xe hơi thoáng mát"` → trả đúng `[Tin 44313458]` với địa chỉ cũ (`Đường Thạnh Xuân 25, Phường Thạnh Xuân, Quận 12`) và địa chỉ mới (`Phường Thới An, Hồ Chí Minh mới`); hỏi tiếp `"Căn 1 có thương lượng hay hẻm xe hơi không?"` trích đúng `"nhà phố hẻm xe hơi, đường Thạnh Xuân 25, phường Thới An (Mới)."` và không bịa thông tin thương lượng.
   - **Mode Gợi ý (`Phường Phú Mỹ` trùng tên mới/cũ — Live HTTP API):**
     - Lượt 1 (`"Tìm nhà riêng phường Phú Mỹ có sổ hồng từ 2 tầng dưới 9 tỷ"`) → `200 OK`, `status="need_clarification"`, trả 2 chip `suggestions = ['Phường Phú Mỹ (Quận 7 cũ – nay là Phường Tân Mỹ)', 'Phường Phú Mỹ (mới)']`.
     - Lượt 2 (chọn chip 1) → `200 OK`, `status="ok"`, trả **5 tin** + ghi chú `"Đã nhận diện Phường Phú Mỹ (Quận 7 – thuộc Phường Tân Mỹ mới)."`
3. **Độ chính xác NLU & Xếp hạng:**
   - `boost_lexical` với chuỗi không dấu phẩy `"hẻm xe hơi nhà mới gần chợ"` nâng điểm tin khớp từ khóa từ `0.65` lên `0.71`, vượt tin nền `0.68` lên Top 1.
   - Kiểm tra độ phủ lọc SQL trong DB thật: `5.827/7.603` tin có `so_do_so_hong`, `3.901/7.603` tin có `floors >= 2`, `2` tin gắn cờ `price_per_m2_mismatch`.
   - `"Căn hộ tầng 12 Quận 2 dưới 5 tỷ"` giữ `floors_min = None`; `"Thủ tục sang tên sổ đỏ cần giấy tờ gì?"` (`out_of_scope`) giữ `legal_groups = []`.

---

## 5. Hướng dẫn chạy kiểm thử trên nhánh `feat/chatbot-improvements`

1. Chuyển sang nhánh mới và đồng bộ migration database (tạo bảng `chat_sessions`):
   ```powershell
   git checkout feat/chatbot-improvements
   cd src/web/housing-backend
   alembic upgrade head
   ```
2. Khởi chạy Backend (`uvicorn app.main:app --port 8000`) và Frontend (`npm run dev -- --port 5173`), sau đó mở `http://localhost:5173/` để trải nghiệm cả 2 chế độ **Gợi ý** và **Dự đoán giá**.
