# Hai chatbot: Gợi ý nhà và Dự đoán giá

Cách hai chatbot hoạt động và giới hạn của chúng. Cách gọi: [api.md](api.md).

## 1. Nguyên tắc

| Nguyên tắc | Cách làm |
|---|---|
| LLM chỉ **hiểu câu** | Trả dữ liệu có cấu trúc (`TurnPlan`, `Extraction`). Câu trả lời do code dựng từ số liệu thật |
| Code có quyền bác LLM | Giá, quận, số, tên địa điểm phải có trong tin nhắn, không thì bỏ |
| Không bịa số | Số lấy từ DB hoặc mô hình; không có thì nói "chưa có" |
| Hỏi lại thay vì đoán | Thiếu, mơ hồ, mâu thuẫn, ngoài biên thì hỏi một câu |
| Từ chối ngoài phạm vi | Tỉnh khác, thuê nhà, pháp lý, thơ/code/đổi vai: chặn bằng cả LLM lẫn code |

Đổi lại, câu trả lời kém tự nhiên hơn để LLM viết, nhưng không bịa giá và khó bị prompt injection.

## 2. Mã nguồn (`src/web/housing-backend/app/services/`)

| Việc | Gợi ý (`recommendation/`) | Dự đoán (`prediction/`) |
|---|---|---|
| Hiểu câu (OpenAI) | `interpreter.py` | `extractor.py` |
| Quy tắc kiểm chứng | `text_rules.py` | `text.py` |
| Điều phối, giữ hội thoại | `service.py` | `chat.py` |
| Tính toán | `search.py` | `geocoder.py`, `remote.py`, `predictor.py` |
| Viết câu trả lời | `writer.py`, `grounding.py` | `chat.py`, `facts.py` |

Dùng chung: `address.py` (danh mục, phường → quận cũ), `area_text.py` (đọc khu vực trong câu), `places.py` (địa điểm có tên), `valuation.py` (so giá tin rao), `assistant_text.py` (câu chào, chip), `formatting.py`.
Hội thoại giữ trong bộ nhớ, mất khi khởi động lại.

## 3. Chat gợi ý

```mermaid
flowchart LR
    M[Tin nhắn] --> TI["LLM → TurnPlan"] --> RULES[Code kiểm chứng] --> INT{intent}
    INT -->|tìm / đổi điều kiện| MERGE[Gộp điều kiện, hỏi lại nếu sai] --> SUM[Tóm tắt, số tin khớp, một câu gợi ý]
    SUM -->|người dùng nhắn ok| HS[HybridSearch]
    HS -->|có tin| OK[Tối đa 5 tin + bản đồ]
    HS -->|không có| NR[Phương án nới điều kiện]
    INT -->|hỏi chi tiết, so sánh, so giá| DET[Trả lời từ DB / mô hình]
    INT -->|chào hỏi, chế độ khác, ngoài phạm vi| FIX[Câu cố định]
```

| Intent | Ví dụ |
|---|---|
| `search`, `refine`, `relax` | "Căn hộ Quận 7 dưới 3 tỷ" → "rẻ hơn chút" → "bỏ điều kiện bệnh viện" |
| `answer_clarification` | trả lời câu bot vừa hỏi |
| `ask_detail`, `compare`, `appraise` | "căn 2 mấy phòng ngủ", "so sánh căn 1 và 3", "căn 2 giá có hợp lý không" |
| `chitchat`, `other_mode`, `reset`, `out_of_scope` | "hi", "định giá nhà tôi", "tìm lại từ đầu", "thuê nhà" |

**Chỉ tìm khi người dùng nhắn "ok"** ("tìm đi", "chốt"…), kể cả khi sửa điều kiện sau kết quả. Trước đó bot gợi ý lần lượt khu vực,
ngân sách, loại nhà, phòng ngủ, diện tích, tiện ích; mỗi điều hỏi một lần. Câu có "tìm luôn" thì tìm ngay ([spec](tasks/search-confirm.md)).

**Điều kiện** cộng dồn qua các lượt:
- Cứng (lọc SQL): giá, diện tích, số phòng ngủ tối thiểu, loại nhà, quận cũ, phường cũ hoặc phường mới, gần loại tiện ích, gần địa điểm có tên.
- Mềm: sở thích như "yên tĩnh, hẻm xe hơi", chỉ để sắp xếp.

**Quy ước:** "3 tỷ" là giá tối đa; "tầm 3 tỷ" là 2,4–3,15 tỷ; "rẻ hơn chút" hạ 10%; "Thủ Đức" gồm cả Quận 2, Quận 9.

**Truy vấn:** lọc cứng bằng SQL + PostGIS → xếp theo vector bge-m3 cộng điểm khớp từ khóa → (tùy chọn) rerank → gộp tin đăng lại →
5 tin. Embedding lỗi thì xếp theo ngày đăng, gắn cờ `degraded`; điều kiện cứng vẫn đúng.

**So giá tin rao:** trả "cao/thấp hơn ước tính Z%", không nói "đắt/rẻ/nên mua".

### Gần địa điểm có tên

"gần đại học công nghệ thông tin" → tìm mờ không dấu và bí danh (UIT, BK…) trong `pois`:
- Một kết quả rõ: lọc bán kính 5 km (hoặc theo người dùng), sắp theo khoảng cách, bản đồ vẽ vòng tròn.
- Nhiều kết quả: liệt kê để chọn. Không có trong DB: tìm bằng Goong rồi hỏi xác nhận. Vẫn không thấy: nói rõ là chưa lọc khoảng cách.
- Quận liền sau tên là địa chỉ của địa điểm, không phải nơi muốn mua: "nhà Bình Tân gần Etown 2 Tân Bình" chỉ lọc Bình Tân. Câu không còn khu vực nào khác thì vẫn tìm ở quận đó.
- "Gần trường/bệnh viện/chợ" chung chung: bán kính 2 km; trường học không tính đại học, cao đẳng.

## 4. Chat dự đoán giá

```mermaid
flowchart LR
    M[Tin nhắn] --> EX["LLM → các trường"] --> G[Code kiểm chứng] --> R{intent}
    R -->|cho thông tin| Q{Đủ loại, quận, diện tích?}
    Q -->|chưa| ASK[Hỏi một trường]
    Q -->|đủ| OPT[Hỏi trường tùy chọn, 'ok' để dự đoán] --> P[Tọa độ → mô hình → giải thích]
    R -->|hỏi| F[Trả lời từ số thật]
    R -->|nếu… thì| W[Dự đoán trên bản sao, không đổi thông tin]
```

- **Bắt buộc:** loại nhà, quận, diện tích. **Tùy chọn:** mặt tiền, phòng ngủ, số tầng, tên đường; hỏi từng cái, "bỏ qua" được.
- **Phường mới → quận cũ:** mô hình chỉ biết quận cũ. 95/102 phường mới thuộc một quận nên đổi ngay; 7 phường còn lại dùng Goong khi có
  số nhà rồi đối chiếu bảng mapping, không chắc thì hỏi. Câu trả lời nói rõ đã đổi sang quận nào.
- **Số bất thường** (căn hộ 400 m²) thì hỏi xác nhận. Biên: 10–2.000 m², 1–20 tầng, 0–20 phòng ngủ, mặt tiền 1–50 m.
- **Tọa độ:** Goong theo tên đường/dự án; không được thì dùng tâm các tin trong phường mới, rồi trong quận. Câu trả lời ghi rõ nguồn.
- **Câu hỏi trả lời được:** vì sao giá này, khoảng tham khảo, mô hình dùng gì, so sánh quận, làm sao chính xác hơn.

### Mô hình

Prediction Server thử nhiều mô hình trên `log(giá/m²)` và giữ bản tốt nhất; chỉ số từng phiên bản xem ở tab Dashboard. Mô hình đã
chốt là ExtraTrees tinh chỉnh ([báo cáo](reports/bao-cao-mo-hinh-du-doan-gia.md)). Server tắt thì backend dùng ExtraTrees cục bộ. Đặc trưng: loại nhà, quận cũ, diện tích, mặt tiền, phòng ngủ, số tầng, tọa độ, khoảng cách tới
Nhà thờ Đức Bà, số trường học trong 1 km và 3 km.

Kết quả gồm giá/m², tổng giá, khoảng tham khảo, trung vị của quận, cảnh báo khi ít dữ liệu. Khoảng tham khảo là phân vị 10–90 của các
cây, **không phải khoảng tin cậy**.

## 5. Công tắc địa chỉ cũ / mới

Công tắc chỉ quyết định tên **nhập nhằng**: "Tân Bình" trần, "phường Tân Phú" có ở cả hai loại. Nói rõ "Quận 7", "phường 14 quận 10",
"phường An Khánh (mới)" thì luôn hiểu đúng. Phường trùng tên ở nhiều quận thì bot hỏi. Bảng quy tắc: [address-mode.md](tasks/address-mode.md).

## 6. Giới hạn

- Giá là **giá rao bán** tham khảo. Cần Giờ có rất ít dữ liệu nên dễ lệch.
- Chỉ ước tính căn hộ chung cư, nhà riêng, biệt thự/liền kề, nhà mặt phố, đất.
- Tên địa điểm viết lạ có thể không nhận ra; trường nhiều cơ sở thì bot hỏi lại.
- Vài địa danh sát ranh Dĩ An, Thủ Dầu Một có thể lọt vào kết quả.
- Mỗi lượt chat tốn phí OpenAI, và Goong khi cần tọa độ.

Yêu cầu chi tiết và tiêu chí kiểm thử: [tasks/](tasks/).
