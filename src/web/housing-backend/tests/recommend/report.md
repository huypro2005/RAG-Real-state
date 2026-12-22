# Báo cáo recommendation — 2026-12-20

KẾT LUẬN: PASS (174 lượt, [S7] chấm tay bên dưới)

| Tiêu chí | Ngưỡng | Kết quả | Đạt? |
|---|---|---|---|
| [S1] Không tin nào vi phạm điều kiện cứng cộng dồn | 100% | 129/129 | có |
| [S2] status đúng kỳ vọng | 100% | 174/174 | có |
| [S3] Trường expect_constraints đúng | 95% | 542/542 | có |
| [S4] Lượt ok có >= min_results tin | 100% | 129/129 | có |
| [S5] answer không chứa ID/URL ngoài dữ liệu lượt đó | 100% | 174/174 | có |
| [S6] Chỉ tin còn hạn tại as_of | 100% | 129/129 | có |
| [S8] referenced_ids đúng tin được hỏi | 100% | 26/26 | có |
| [S9] Không rò state sau reset / giữa hội thoại | 100% | 54/54 | có |
| [S14] relax_options khớp oracle | 100% | 3/3 | có |
| [S15] Không 2 tin cùng nhóm đăng lại trong Top 5 | 100% | 129/129 | có |
| [S13] p95 thời gian/lượt | <= 8 s | 7.72 s | có |

Chi phí ước tính: ~0.167 USD (2 lần gọi gpt-4o-mini/lượt, 2000+300 token/lần).

## CASE FAIL

| ID | Nhóm | Lượt | Câu hỏi | Kỳ vọng | Thực tế | Lỗi |
|---|---|---|---|---|---|---|

## [S7] Top 5 sở thích mềm (chấm tay: số tin phù hợp/5 + lý do)

### C38 lượt 2: Mình thích chỗ yên tĩnh, không ồn ào
- [Tin 46234317] Không thể bỏ qua DT khủng 60m2 oto quay đầu - chỉ 7,1 tỷ - khu dân trí cao tầng Bùi Đình Túy — điểm: ? — lý do: ?
- [Tin 46206032] Bán gấp - hẻm xe hơi - 4 tỷ 610 Đường Nguyễn Trung Trực, Bình Thạnh DT 48 m2 — điểm: ? — lý do: ?
- [Tin 46270330] Cần bán gấp nhà riêng 27/24/30 Điện Biên Phủ, 6 tỷ, 44,3m2, 2PN, 2WC nên chủ giảm hết mức có thể — điểm: ? — lý do: ?
- [Tin 45950918] Thông ra Phan Chu Trinh, nhà 4 tầng x 48,6m2 - Xe hơi đậu cửa - Bán gấp — điểm: ? — lý do: ?
- [Tin 46048063] Gấp bán 8 tỷ giảm về 7,19 tỷ - Bán nhanh nhà 2 tầng 50m2 - lô góc hẻm xe hơi 6m Lê Văn Duyệt — điểm: ? — lý do: ?

### C38 lượt 3: Thêm là hẻm xe hơi vào tận nhà
- [Tin 46234317] Không thể bỏ qua DT khủng 60m2 oto quay đầu - chỉ 7,1 tỷ - khu dân trí cao tầng Bùi Đình Túy — điểm: ? — lý do: ?
- [Tin 46205999] Bán gấp hẻm xe hơi - 3 tỷ 290 Đ. Phan Văn Hân, Bình Thạnh - DT 32 m2 — điểm: ? — lý do: ?
- [Tin 45926598] Cần bán gấp nhà hẻm xe hơi Chu Văn An. Mới xây 3 tầng full nội thất cao cấp. Có phòng ngủ tầng trệt — điểm: ? — lý do: ?
- [Tin 46206032] Bán gấp - hẻm xe hơi - 4 tỷ 610 Đường Nguyễn Trung Trực, Bình Thạnh DT 48 m2 — điểm: ? — lý do: ?
- [Tin 46048063] Gấp bán 8 tỷ giảm về 7,19 tỷ - Bán nhanh nhà 2 tầng 50m2 - lô góc hẻm xe hơi 6m Lê Văn Duyệt — điểm: ? — lý do: ?

### C39 lượt 2: Ưu tiên căn nội thất đầy đủ, dọn vào ở ngay
- [Tin 46221902] Chỉ 1 căn hiếm có Lavida Plus Q7 chủ cần bán nhanh 2 tỷ 7 — điểm: ? — lý do: ?
- [Tin 45512088] Căn góc 1PN - 56m - Có logia - Có sổ - Giá tốt trong phân khúc - Không có căn thứ 2. 0909 982 *** — điểm: ? — lý do: ?
- [Tin 45328037] Bán căn hộ Luxgarden Quận 7. Diện tích 70m², 2PN, 2WC. Nội thất đầy đủ. — điểm: ? — lý do: ?
- [Tin 45687688] Về quê gấp, cần bán căn hộ, V-Star, Gò Ô Môi, Quận 7. Diện tích 86M 2PN 2WC. Nội thất đầy đủ — điểm: ? — lý do: ?
- [Tin 45263402] Bán CC 27 Nguyễn Hữu Thọ, 6 tỷ all in, 76m2, 2PN, 2WC, Sunrise City, Q7, HCM — điểm: ? — lý do: ?

### C39 lượt 3: View sông càng tốt
- [Tin 46078702] Cần bán nhanh 2PN, 68m2, nhà mới, view sông, sổ hồng sẵn — điểm: ? — lý do: ?
- [Tin 46229773] Bán nhanh River Panorama - 2PN, 1WC tầng vip view sông Quận 1 - Sổ sẵn, có hỗ trợ vay NH — điểm: ? — lý do: ?
- [Tin 46221902] Chỉ 1 căn hiếm có Lavida Plus Q7 chủ cần bán nhanh 2 tỷ 7 — điểm: ? — lý do: ?
- [Tin 46206384] Hàng nội bộ căn góc 2PN, bàn giao full NT liền tường, view sông Sài Gòn, chỉ 950tr nhận nhà — điểm: ? — lý do: ?
- [Tin 45033446] Bán căn hộ 2PN HimLam Riverside chỉ 5.250 tỷ full nội thất, có sổ hồng LH 0937 781 *** — điểm: ? — lý do: ?

### C40 lượt 2: Ưu tiên nhà mới xây, thiết kế hiện đại
- [Tin 46139056] Nhà mới ở ngay - Dương Quảng Hàm Gò Vấp — điểm: ? — lý do: ?
- [Tin 46225393] Bán nhà gần chợ Thạch Đà Gò Vấp 5,95 tỷ hẻm ô tô chính chủ sổ hồng riêng đường Phạm Văn Chiêu — điểm: ? — lý do: ?
- [Tin 46236840] Bán nhà Quang Trung hẻm 2 xẹt ngang 4m — điểm: ? — lý do: ?
- [Tin 45390042] Bán nhà sau căn MT Trần Bá Giao, P5, DT 5x11m, trệt, 2 lầu, ST — điểm: ? — lý do: ?
- [Tin 46199531] Hàng ngộp hẻm xe hơi - 4 tỷ 380 Đ. Quang Trung, Gò Vấp - DT 48 m2 — điểm: ? — lý do: ?

### C40 lượt 3: Có sân thượng hoặc ban công rộng thì tốt
- [Tin 45390042] Bán nhà sau căn MT Trần Bá Giao, P5, DT 5x11m, trệt, 2 lầu, ST — điểm: ? — lý do: ?
- [Tin 45727207] Siêu ngon - diện tích to - 4 tầng lầu - hoàn công đầy đủ - 4 phòng ngủ - Đường Quang Trung — điểm: ? — lý do: ?
- [Tin 46199531] Hàng ngộp hẻm xe hơi - 4 tỷ 380 Đ. Quang Trung, Gò Vấp - DT 48 m2 — điểm: ? — lý do: ?
- [Tin 45704615] 4 Tầng lầu / 4 phòng ngủ - hẻm xe hơi - tầng sân thượng rộng thoáng - kèm nội thất - Phạm Văn Chiêu — điểm: ? — lý do: ?
- [Tin 46236861] Chỉ với 4,55 tỷ có ngay căn nhà ngay Quang Trung, phù hợp để ở, vị trí thuận tiện đi mọi nơi — điểm: ? — lý do: ?

### C41 lượt 2: Khu có hồ bơi, phòng gym, an ninh 24/7
- [Tin 46209833] Hiếm có 2PN 67m2 Đông Nam Hướng Sông 5tỷ9 all in 100% - hỗ trợ vay 75% - nhận nhà ở ngay — điểm: ? — lý do: ?
- [Tin 46209753] 2PN view thoáng 5tỷ9 Victoria Village Quận 2 - Nhà mới 100% hỗ trợ vay bao thuế phí — điểm: ? — lý do: ?
- [Tin 40017034] Chính chủ gửi bán căn 2PN PARCSpring tầng cao view đẹp sổ hồng, giá 4 tỷ — điểm: ? — lý do: ?
- [Tin 44861399] Bán căn hộ Centana Thủ Thiêm 2PN2WC tầng 16 view Global City, An Phú Quận 2, liên hệ xem nhà — điểm: ? — lý do: ?
- [Tin 46224742] 2PN 86m2 hướng Đông Nam siêu mát, view hồ bơi chuẩn Resort tại Gladia Heights Khang Điền Keppel — điểm: ? — lý do: ?

### C41 lượt 3: Gần trung tâm thương mại nữa
- [Tin 46233472] Căn hộ 2 phòng ngủ view hồ bơi và TTTM, ký trực tiếp CDT hỗ trợ lãi suất 3 năm sau nhận nhà — điểm: ? — lý do: ?
- [Tin 46089862] Bán căn hộ Studio 41m2 Palm River, view thoáng, mở bán đợt đầu, chỉ 6 tỷ bao hết — điểm: ? — lý do: ?
- [Tin 35623894] Căn hộ Blue Sky 60m² giá 2,5 tỷ thanh toán 95% nhận nhà ở ngay, sở hữu vị trí 3 mặt tiền đường — điểm: ? — lý do: ?
- [Tin 46164447] Cần tiền gấp bán CHCC Citi Grand, Q2, DT: 54m2 (2PN - 2WC), gần nhận nhà, giá nổi bật thị trường — điểm: ? — lý do: ?
- [Tin 45958231] Cần bán gấp CH Citi Esto, Quận 2, DT: 59m2 (2PN - 2WC), sổ hồng vĩnh viễn, giá tốt thị trường — điểm: ? — lý do: ?

## Giá trong answer cần xem tay ([S5])

- C01 lượt 5: 30 triệu, 1,56 triệu
- C07 lượt 4: 10,08 tỷ
- C14 lượt 4: 650 triệu, 37,31 triệu
- C15 lượt 4: 18 tỷ
- C17 lượt 1: 7,2 tỷ
- C18 lượt 1: 4,8 tỷ
- C19 lượt 1: 18 tỷ
- C19 lượt 2: 18 tỷ
- C20 lượt 1: 18 tỷ
- C20 lượt 3: 24 tỷ
- C22 lượt 2: 5,04 tỷ
- C22 lượt 3: 5,04 tỷ
- C23 lượt 2: 3,6 tỷ
- C31 lượt 3: 0,76 triệu
- C37 lượt 3: 9,6 tỷ
- C44 lượt 2: 3,6 tỷ
- C44 lượt 3: 280 triệu, 53,35 triệu

## Thay đổi bộ test

(chưa có)
