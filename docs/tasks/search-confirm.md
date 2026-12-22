# Chat gợi ý: hỏi thêm rồi mới tìm khi người dùng nhắn "ok"

Trước đây "tôi muốn mua nhà ở Gò Vấp" trả ngay 5 tin. Nay trợ lý ghi nhận điều kiện, gợi ý thông tin nên bổ sung và
chỉ tìm khi người dùng đồng ý, giống luồng của chat dự đoán giá.

## 1. Luồng

```text
câu nêu/sửa/bỏ điều kiện → ghi điều kiện → tóm tắt + một câu hỏi gợi ý + chip → "ok" → tìm → danh sách tin
```

Ví dụ:

> **Người dùng:** tôi muốn mua nhà ở Gò Vấp
> **Trợ lý:** Mình ghi nhận: Quận Gò Vấp. Hiện có 1.234 tin khớp. Ngân sách của bạn khoảng bao nhiêu? Bạn có thể trả lời, hoặc nhắn **ok** để mình tìm luôn.
> *(chip: "Dưới 3 tỷ", "Từ 3 đến 5 tỷ", "Từ 5 đến 10 tỷ", "Bỏ qua", "Tìm ngay")*

## 2. Quy tắc

- **S1** Mọi lượt tìm, kể cả sửa điều kiện sau khi đã có kết quả, chỉ chạy khi người dùng xác nhận. Không xác nhận thì không trả danh sách tin.
- **S2** Xác nhận là câu chỉ gồm "ok", "oke", "okay", "tìm đi", "tìm luôn", "tìm ngay", "chốt", "đồng ý", "xong", "đủ rồi"... (có hoặc không dấu), do code nhận, không gọi LLM.
  Câu vừa nêu điều kiện vừa có "tìm luôn"/"tìm ngay"/"tìm đi" thì ghi điều kiện rồi tìm ngay. "Tìm căn hộ Quận 7" không phải xác nhận.
- **S3** Gợi ý lần lượt điều kiện còn thiếu, mỗi điều kiện hỏi **một lần**, mỗi lượt một câu: khu vực → ngân sách → loại nhà → phòng ngủ (bỏ qua nếu là đất, kho xưởng) → diện tích → tiện ích gần nhà (trường học, bệnh viện, chợ).
  Hỏi hết thì chỉ tóm tắt và mời nhắn "ok". "Bỏ qua", "không biết", "sao cũng được" thì sang câu kế.
- **S4** Câu trả lời cộc lốc được hiểu theo câu vừa hỏi ("5 tỷ", "3", "căn hộ", "gần trường").
- **S5** Tóm tắt nêu các điều kiện đang có và **số tin khớp** do SQL đếm, cùng bộ lọc với lúc tìm. 0 tin thì nói ngay và đưa phương án nới, không đợi "ok".
- **S6** "ok" khi đang chờ một xác nhận khác (giá lạ, chọn địa điểm, chọn quận của phường) là trả lời câu đó; xong thì quay về bước tóm tắt, chưa tìm.
- **S7** "ok" khi chưa có khu vực, ngân sách lẫn địa điểm: hỏi lại như hiện nay, không tìm trên toàn bộ dữ liệu.
- **S8** "ok" lặp lại khi điều kiện không đổi từ lần tìm trước: nhắc rằng kết quả đang hiển thị là cho điều kiện này và gợi ý cách thu hẹp, không tìm lại.
- **S9** Phương án nới kèm sẵn ý "tìm luôn" trong `message`, nên bấm là tìm ngay.
- **S10** Hỏi chi tiết, so sánh, định giá tin, chào hỏi, ngoài phạm vi: giữ như cũ, không cần "ok". Điều kiện chờ tìm vẫn được giữ.
- **S11** Trạng thái mới `collecting` (đang hỏi) và `ready` (đã hỏi hết) trong phản hồi; `suggestions` mang chip. `listings` rỗng ở hai trạng thái này.

## 3. Giao diện

- **U1** Hiện chip `suggestions` cho lượt `collecting`/`ready`, có nút "Tìm ngay" nổi bật hơn. Chỉ lượt cuối bấm được.
- **U2** Danh sách tin và bản đồ của lần tìm trước giữ nguyên trong khi đang hỏi thêm.
- **U3** Lời giới thiệu nói trước rằng trợ lý sẽ hỏi thêm vài ý và chỉ tìm khi nhắn "ok". Mock theo luồng mới.

## 4. Nghiệm thu

- **K1** Unit test cho từng mã S, không gọi OpenAI.
- **K2** Bộ kịch bản hội thoại `src/web/housing-backend/tests/recommend/confirm_scenarios.json`: ít nhất 30 kịch bản nhiều lượt, phủ S1–S11 và cả hai chế độ địa chỉ (spec [address-mode.md](address-mode.md)), chạy bằng pytest với LLM giả.
- **K3** Bộ kịch bản cũ (`scenarios.json`) vẫn chấm được: bộ chạy tự gửi thêm "ok" ở lượt cần tìm; kỳ vọng về tin không đổi.
