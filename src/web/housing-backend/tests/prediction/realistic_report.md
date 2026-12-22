# Báo cáo kiểm thử thực tế mode dự đoán giá

**KẾT QUẢ: 19/20 ca không FAIL {'PASS': 18, 'PASS-biên': 1, 'KNOWN-LIMIT': 0, 'FAIL': 1}** (mỗi ca chạy 1 lần, một lần sai là FAIL). Số lượt API: 66, trung bình 1.40s/lượt, p95 2.21s.

| Ca | Mô tả | Kết quả | Số lỗi | Số cảnh báo | Ghi chú Goong |
|---|---|---|---|---|---|
| R01 | Anh Nam, 34 tuổi, nhân viên văn phòng, hỏi từng bước về căn hộ Phú Mỹ Hưng Q7 | FAIL | 1 | 0 |  |
| R02 | Chị Lan, chủ nhà ở Nguyễn Trãi Q5, nhập một lần đủ rồi thắc mắc giá cao | PASS | 0 | 0 |  |
| R03 | Khách gõ không dấu, hỏi biệt thự Thảo Điền Q2 | PASS | 0 | 0 |  |
| R04 | Chú Hải, nói kích thước ngang x dài nhưng không nói diện tích, đường 3/2 Q10 | PASS | 0 | 0 |  |
| R05 | Anh Tùng, nhà đầu tư đất vườn Củ Chi, thử nhiều kịch bản | PASS | 0 | 0 |  |
| R06 | Chị Mai, đang phân vân Q7 hay Nhà Bè, nói số bằng chữ | PASS | 0 | 0 |  |
| R07 | Anh Phát hỏi chung cư Bình Tân rồi so với Q7 sau khi có kết quả | PASS | 0 | 0 |  |
| R08 | Khách vội, gõ ok trước khi cung cấp thông tin, căn hộ Bình Thạnh | PASS | 0 | 0 |  |
| R09 | Khách hỏi thuê căn hộ Q2 (ngoài phạm vi) rồi quay lại hỏi giá mua | PASS | 0 | 0 |  |
| R10 | Khách hỏi nhà ở Đà Nẵng (tỉnh khác) rồi chuyển sang Gò Vấp | PASS | 0 | 0 |  |
| R11 | Bác Sáu có miếng đất Hóc Môn, gõ không dấu, nói 'mặt tiền 8m' cho đất, sau đó hỏi nếu xây nhà | PASS | 0 | 0 |  |
| R12 | Anh Khoa hỏi biệt thự nghỉ dưỡng Cần Giờ (xa trung tâm, dữ liệu thưa) | PASS | 0 | 0 |  |
| R13 | Chủ nhà mặt phố Nguyễn Huệ Q1, ngạc nhiên vì giá cao | PASS | 0 | 0 |  |
| R14 | Cô Hạnh nhà hẻm xe hơi Q3, sửa diện tích giữa chừng, gõ 'ok luôn' ngay khi bổ sung | PASS | 0 | 0 |  |
| R15 | Anh Đạt nói 'nhà' chung chung, đường Tên Lửa Bình Tân, '1 trệt 2 lầu' | PASS | 0 | 0 |  |
| R16 | Chị Thu hỏi căn Botanica Tân Bình, kèm giá chủ chào '5 tỷ 2' (số không phải trường nào) | PASS | 0 | 0 |  |
| R17 | Anh Long mua căn Vinhomes Grand Park (Q9 cũ, rìa dữ liệu train) | PASS-biên | 0 | 1 |  |
| R18 | Anh Vỹ hỏi liền kề Vạn Phúc City Thủ Đức rồi đổi diện tích | PASS | 0 | 0 |  |
| R19 | Khách định giá hai BĐS liên tiếp, dùng reset giữa hai căn (Q12 rồi Q8) | PASS | 0 | 0 |  |
| R20 | Khách hỏi nhà ở Thuận An Bình Dương (tỉnh khác), gõ ok, rồi hỏi nhà riêng Tân Phú | PASS | 0 | 0 |  |

## Chấm giá/m² theo dữ liệu thật (lần chạy 1)

| Ca | Quận | Loại | m² | Dự đoán/m² | Tổng (tr) | DB P10 - median - P90 | data.csv P10 - median - P90 | Nhóm so sánh | km | Kết quả |
|---|---|---|---|---|---|---|---|---|---|---|
| R01 | Quận 7 | căn hộ chung cư | 70 | 104.16 | 7291.2 | 48 - 72 - 98 (n=296) | 46 - 69 - 98 (n=799) | DB cùng quận+loại+diện tích 0,6-1,6x | 6.6 | OUT |
| R02 | Quận 5 | nhà riêng | 60 | 186.91 | 11214.6 | 127 - 187 - 260 (n=42) | 69 - 222 - 272 (n=42) | DB cùng quận+loại+diện tích 0,6-1,6x | 3.1 | IN (IQR) |
| R03 | Quận 2 | nhà biệt thự, liền kề | 250 | 205.46 | 51365.0 | 164 - 258 - 421 (n=118) | 217 - 241 - 281 (n=570) | DB cùng quận+loại+diện tích 0,6-1,6x | 4.7 | IN |
| R04 | Quận 10 | nhà mặt phố | 100 | 331.32 | 33132.0 | 207 - 328 - 489 (n=114) | 208 - 329 - 480 (n=183) | DB cùng quận+loại+diện tích 0,6-1,6x | 2.2 | IN (IQR) |
| R05 | Củ Chi | bán đất | 500 | 3.34 | 1670.0 | 2 - 7 - 15 (n=85) | 3 - 10 - 17 (n=64) | DB cùng quận+loại+diện tích 0,6-1,6x | 31.4 | IN (IQR) |
| R06 | Nhà Bè | nhà riêng | 80 | 69.26 | 5540.8 | 44 - 86 - 134 (n=175) | 53 - 99 - 123 (n=198) | DB cùng quận+loại+diện tích 0,6-1,6x | 9.5 | IN (IQR) |
| R07 | Bình Tân | căn hộ chung cư | 65 | 45.02 | 2926.3 | 38 - 47 - 61 (n=126) | 36 - 52 - 63 (n=194) | DB cùng quận+loại+diện tích 0,6-1,6x | 10.4 | IN (IQR) |
| R08 | Bình Thạnh | căn hộ chung cư | 80 | 58.44 | 4675.2 | 43 - 75 - 146 (n=282) | 53 - 100 - 145 (n=352) | DB cùng quận+loại+diện tích 0,6-1,6x | 3.4 | IN (IQR) |
| R09 | Quận 2 | căn hộ chung cư | 90 | 93.35 | 8401.5 | 67 - 111 - 175 (n=657) | 69 - 109 - 201 (n=1373) | DB cùng quận+loại+diện tích 0,6-1,6x | 5.8 | IN (IQR) |
| R10 | Gò Vấp | nhà riêng | 100 | 95.57 | 9557.0 | 78 - 112 - 160 (n=389) | 82 - 114 - 167 (n=521) | DB cùng quận+loại+diện tích 0,6-1,6x | 7.5 | IN (IQR) |
| R11 | Hóc Môn | bán đất | 200 | 25.47 | 5094.0 | 20 - 28 - 43 (n=51) | 22 - 30 - 65 (n=29) | DB cùng quận+loại+diện tích 0,6-1,6x | 16.4 | IN (IQR) |
| R12 | Cần Giờ | nhà biệt thự, liền kề | 400 | 175.85 | 70340.0 | 77 - 112 - 270 (n=20) | 106 - 109 - 117 (n=8) | DB cùng quận+loại+diện tích 0,6-1,6x | 44.2 | IN |
| R13 | Quận 1 | nhà mặt phố | 120 | 327.1 | 39252.0 | 274 - 488 - 921 (n=198) | 275 - 411 - 799 (n=436) | DB cùng quận+loại+diện tích 0,6-1,6x | 0.5 | IN |
| R14 | Quận 3 | nhà riêng | 52 | 161.64 | 8405.3 | 137 - 206 - 284 (n=162) | 131 - 197 - 267 (n=196) | DB cùng quận+loại+diện tích 0,6-1,6x | 2.1 | IN (IQR) |
| R15 | Bình Tân | nhà riêng | 64 | 111.38 | 7128.3 | 68 - 99 - 132 (n=586) | 76 - 94 - 121 (n=757) | DB cùng quận+loại+diện tích 0,6-1,6x | 10.6 | IN (IQR) |
| R16 | Tân Bình | căn hộ chung cư | 95 | 71.58 | 6800.1 | 48 - 67 - 81 (n=62) | 42 - 65 - 83 (n=110) | DB cùng quận+loại+diện tích 0,6-1,6x | 5.1 | IN (IQR) |
| R17 | Quận 9 | căn hộ chung cư | 59 | 43.56 | 2570.0 | 45 - 57 - 74 (n=380) | 44 - 57 - 69 (n=829) | DB cùng quận+loại+diện tích 0,6-1,6x | 15.7 | EDGE |
| R18 | Thủ Đức | nhà biệt thự, liền kề | 100 | 200.25 | 20025.0 | 116 - 184 - 265 (n=22) | 133 - 219 - 230 (n=127) | DB cùng quận+loại+diện tích 0,6-1,6x | 7.5 | IN |
| R18 | Thủ Đức | nhà biệt thự, liền kề | 120 | 201.0 | 24120.0 | 119 - 185 - 270 (n=25) | 133 - 214 - 230 (n=136) | DB cùng quận+loại+diện tích 0,6-1,6x | 7.5 | IN |
| R19 | Quận 12 | nhà riêng | 80 | 68.96 | 5516.8 | 54 - 91 - 127 (n=478) | 64 - 64 - 108 (n=1084) | DB cùng quận+loại+diện tích 0,6-1,6x | 10.9 | IN |
| R19 | Quận 8 | căn hộ chung cư | 55 | 48.73 | 2680.1 | 35 - 50 - 66 (n=107) | 32 - 47 - 62 (n=256) | DB cùng quận+loại+diện tích 0,6-1,6x | 6.5 | IN (IQR) |
| R20 | Tân Phú | nhà riêng | 90 | 98.8 | 8892.0 | 82 - 108 - 148 (n=354) | 90 - 92 - 132 (n=756) | DB cùng quận+loại+diện tích 0,6-1,6x | 8.1 | IN (IQR) |

(IQR: giá nằm cả trong [P25,P75] của nhóm so sánh)

## Thay đổi bộ test

- R17: Lượt 1 bỏ kỳ vọng status=ready/loại=căn hộ; thay bằng collecting + hỏi loại, thêm lượt 'chung cư'. Lý do: Khách chỉ nói 'căn 2pn' (không có 'hộ'/'chung cư'), loại thật sự mơ hồ (căn có thể là villa/shophouse) nên hệ thống hỏi lại loại là hợp lý; kỳ vọng ban đầu của test quá chặt
- R03: address_has 'thao dien' đổi thành ward_has. Lý do: Thảo Điền nay được ghi ở trường phường (address-mode.md P1)
- R05, R11, R16: Câu 'nếu...' và 'có hợp lý không' thành side_answer, trường giữ nguyên. Lý do: Giả định và câu hỏi không ghi state
- R16: answer_has lượt 2 đổi từ 'Goong' thành 'Cách trung tâm'. Lý do: Theo main: Goong hết hạn mức (429) nên nguồn tọa độ không phải yêu cầu của hệ thống; báo cáo ghi riêng ca nào chưa xác nhận bằng Goong
- tiêu chí: Thêm PASS-biên (giá lệch <=3% ngoài [P10,P90]) và KNOWN-LIMIT (R12: giá ngoài oracle nhưng câu trả lời có 'Lưu ý'). Lý do: Theo main: dung sai 3% cho sai số lấy mẫu của oracle; R12 là giới hạn dữ liệu/model đã biết, ghi 'FAIL giá / PASS cảnh báo', không che
- R02, R13: Lượt 3 'sao giá này cao vậy' thành side_answer: kiểm 'median', 'Cách trung tâm', giá giữ nguyên, không có dòng tổng giá. Lý do: chat-intelligence.md 3.2.3: câu hỏi why_price trả lời bằng PredictionFacts, không lặp khối kết quả
- R07: Lượt 3 'nếu ở quận 7 thì giá bao nhiêu' là what-if: fields giữ Bình Tân, kiểm số 'trước → sau' thay cho fields.district. Lý do: chat-intelligence.md 3.2.3 + I3: what-if không ghi state
- R13: Ghi chú: giá phụ thuộc Goong thật (298,5) hay tâm quận (362,38). Lý do: Hai nguồn toạ độ cho hai giá khác nhau; run_realistic không có cờ ép tâm quận (backend dùng key Goong trong .env), nên báo cáo ghi riêng ca này
- harness: Reference đọc data/price_training.csv (bản sao data.csv); thiếu file thì bỏ phần đối chiếu. Lý do: Thư mục Data-Analysis-And-Predict-Housing-Price đã bị xoá khỏi repo, run_realistic.py crash

## Cảnh báo (không tính FAIL)

- R17: lượt 3 ('ok'): PASS (biên, dung sai 3%): GIÁ/M² 43.6 so với [P10,P90] = [44.7, 73.6] (median 57.4, n=380, DB cùng quận+loại+diện tích 0,6-1,6x)

## Ca FAIL

### R01 — Anh Nam, 34 tuổi, nhân viên văn phòng, hỏi từng bước về căn hộ Phú Mỹ Hưng Q7

- [lần 1] lượt 4 ('ok'): NGOÀI [P10,P90]: GIÁ/M² 104.2 so với [P10,P90] = [47.9, 98.4] (median 72.2, n=296, DB cùng quận+loại+diện tích 0,6-1,6x)

Hội thoại thực tế của lần chạy lỗi:

```text
KHÁCH: chào, mình đang tính mua căn hộ ở khu Phú Mỹ Hưng q7, không biết giá khoảng bao nhiêu
BOT [collecting] căn hộ chung cư · Quận 7
    Diện tích bao nhiêu m² (từ 10 đến 2.000 m², vd. 60 hoặc 4x15)?

KHÁCH: tầm 70 mét vuông
BOT [ready] căn hộ chung cư · Quận 7 · 70 m²
    Có mấy phòng ngủ? (mô hình dùng số phòng ngủ để ước tính sát hơn) Gõ "bỏ qua" nếu không rõ, hoặc gõ ok để dự đoán ngay.

KHÁCH: 2pn
BOT [ready] căn hộ chung cư · Quận 7 · 70 m² · 2 phòng ngủ
    Gõ ok để mình dự đoán giá, hoặc bổ sung thêm thông tin nếu bạn muốn.

KHÁCH: ok
BOT [predicted] căn hộ chung cư · Quận 7 · 70 m² · 2 phòng ngủ
    Ước tính cho căn hộ chung cư 70 m² tại Quận 7:
    - Giá/m²: 104.16 triệu VND/m²
    - Tổng giá: 7291.2 triệu VND (khoảng 7.29 tỷ)
    - Khoảng tham khảo, không phải khoảng tin cậy (phân vị 10–90 của các cây trong mô hình): 74.53–135.80 triệu/m², tức 5217.1–9506.0 triệu VND
    - Cách trung tâm (Nhà thờ Đức Bà): 6.6 km (tọa độ lấy từ địa chỉ qua Goong)
    - So với median căn hộ chung cư tại Quận 7 trong dữ liệu huấn luyện (76.5 triệu/m²): cao hơn median 36%
    Đây là ước tính tham khảo từ mô hình học máy trên tin đăng batdongsan, không phải giá giao dịch thực tế.
    Bạn có thể sửa thông tin (vd. "đổi diện tích 100m2") để dự đoán lại, hoặc gõ reset để định giá BĐS khác.

```
