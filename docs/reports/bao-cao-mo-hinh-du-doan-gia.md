# Báo cáo mô hình dự đoán giá

Chốt mô hình dự đoán giá/m² ngày 22/12/2026. Số liệu chi tiết, biểu đồ và bảng đầy đủ:
[bao-cao-mo-hinh-du-doan-gia.html](bao-cao-mo-hinh-du-doan-gia.html) (mở bằng trình duyệt, không cần mạng).

## 1. Quyết định

**Extra Trees, target `log(giá/m²)`, tham số đã tinh chỉnh** (400 cây, `min_samples_leaf=2`, `max_depth=20`),
**11 cột**: 9 cột cơ bản cộng số trường học trong 1 km và 3 km.
Tham số nằm ở một nơi: `EXTRA_TREES_PARAMS` trong
[constants.py](../../src/web/housing-backend/app/services/prediction/constants.py). Prediction Server và script train
dự phòng của backend cùng dùng hằng số này.

Server vẫn tự so 5 họ mô hình mỗi lần retrain, tất cả dùng bộ 11 cột. Luật chọn: lấy CV R² cao nhất; họ nào kém
không quá 1 độ lệch chuẩn thì coi là hòa, và chọn họ đơn giản nhất. XGBoost và LightGBM cũng dùng tham số đã tinh
chỉnh, để cuộc so sánh công bằng.

**Vì sao luôn dùng 11 cột.** Bản 9 cột chỉ hòa trên CV (0,8495 so với 0,8507; chênh 0,0012, nhỏ hơn độ lệch chuẩn
0,0014). Luật cũ "hòa thì chọn ít cột" vì vậy sẽ chọn bản 9 cột. Nhưng:

- bản 11 cột nhỉnh hơn ở mọi chỉ số test;
- lúc dự đoán, backend vẫn đếm số trường để hiển thị, nên thêm 2 cột không tạo thêm phụ thuộc nào;
- mô hình dùng đúng con số mà câu trả lời hiển thị, và khớp với chủ đề đặc trưng tiện ích của đề tài.

Model cũ 9 cột vẫn phục vụ được, vì pipeline có bước chọn cột.

## 2. Đã chạy gì

Hai lần chạy trên Kaggle CPU (dataset riêng tư, không internet). Script nằm ở
[kaggle_experiment/](../../src/notebook/predictionEDA/kaggle_experiment/): `export_table.py` →
`launch.py push` / `launch.py wait` → `build_report.py`.

- **Dữ liệu**: đúng bảng huấn luyện của server, gồm 15.248 tin đăng 09/07–15/12/2026, cùng `TrainingTableCleaner`.
  Test cố định `crc32(listing_id) % 5 == 0` có 3.001 tin. Train còn 11.175 tin sau luật ngoại lai. Cấu hình cũ
  cho ra **đúng** số của run 7 đang chạy (R² log 0,8356, MAE 31,09), nên cách chạy trên Kaggle khớp server.
- **Lần 1**: 5 mô hình (Extra Trees, Random Forest, HistGB, XGBoost, LightGBM) × 3 bộ cột (9 cột; thêm trường
  học; thêm trường học, bệnh viện, chợ). Sau đó chạy `RandomizedSearchCV` 20 lần cho 3 họ có CV cao nhất.
- **Lần 2**: tham số đã chốt, so bộ 9 cột với bộ 11 cột.
- **Lần 3**: đúng cấu hình triển khai (chỉ bộ 11 cột). Thêm kiểm tra chia theo thời gian (test là tin đăng
  12–15/12) và độ phủ của khoảng tham khảo.

## 3. Kết quả chính

| | Baseline (median quận × loại) | Đang chạy (run 7) | **Chốt** |
|---|---|---|---|
| CV R² (log) | — | 0,8469 | **0,8507** |
| Test R² (log) | 0,722 | 0,836 | 0,838 |
| Test MAE (triệu/m²) | 39,8 | 31,1 | 31,1 |
| Test MAPE | 34,7% | 22,7% | 22,8% |
| Test Median APE | 21,6% | 13,7% | 13,9% |
| RMSE log trên train | — | 0,006 | 0,102 |
| Kích thước file | — | 315 MB | 239 MB |
| Khoảng p10–p90 phủ giá thật | — | 63% | 65% |

**Cách đọc:**

- **Không mô hình nào tốt hơn hẳn.** Các mô hình cây đứng đầu chênh nhau dưới 0,005 CV R² và dưới 1 điểm % MAPE.
  LightGBM và XGBoost tinh chỉnh nhỉnh hơn một chút trên test, nhưng thua trên CV. Chúng cũng không có khoảng giá
  theo từng cây mà chatbot đang hiển thị.
- **So với run 7, test gần như bằng nhau** (chênh trong mức nhiễu). Vẫn đổi vì:
  - luật chọn theo CV đã định trước, không chọn theo test;
  - mô hình bớt học thuộc dữ liệu train;
  - file nhỏ hơn 24%;
  - khoảng tham khảo hẹp hơn (cao/thấp 1,58 lần thay vì 1,66) mà vẫn phủ nhiều giá thật hơn.
- **Tốt hơn baseline rõ ràng**: Median APE từ 21,6% xuống 13,9%.
- **Chia theo thời gian cho kết quả tương đương** (R² log 0,845, MAPE 23,6%), nên số đo không bị lạc quan nhiều.
- **Biến tiện ích giúp rất ít.** Trường học chỉ tăng CV R² thêm khoảng 0,001; bệnh viện và chợ không giúp thêm,
  vì chúng trùng thông tin với vị trí. Kết quả này khớp với A/B Testing ở bước 12 của notebook.

## 4. Mô hình tốt và yếu ở đâu (Median APE trên test)

| Tốt | Yếu |
|---|---|
| Căn hộ 7,9% · nhà riêng 12,8% · biệt thự 13,5% | Đất 19,2% · nhà mặt phố 20,0% · kho xưởng 41% (9 tin) |
| Cách trung tâm 5–15 km: khoảng 12,5% | Dưới 5 km 16,1% · trên 15 km 19,9% |
| Nhà Bè, Quận 6, Tân Phú: 9–11% | Quận 1 24%, Quận 2 19%, Bình Chánh 20%, Củ Chi 32% |

Hai biến quan trọng nhất là khoảng cách tới trung tâm (29%) và loại nhà (22%). Số trường chiếm 18% (3 km: 13%,
1 km: 5%). Tọa độ và quận chiếm thêm khoảng 18%.

## 5. Hạn chế

- Dữ liệu là giá rao, không phải giá giao dịch. Chỉ có một nguồn (batdongsan.com.vn), trong 5 tháng.
- Khoảng tham khảo p10–p90 của các cây chỉ phủ khoảng 65% giá thật. Đây không phải khoảng tin cậy
  ([chatbot.md](../chatbot.md) đã ghi rõ).
- Điểm CV sau tinh chỉnh hơi lạc quan, vì tham số được chọn bằng chính CV đó. Test chưa từng dùng để chọn, và nó cho
  thấy mức cải thiện thật gần bằng 0.
- Test chia theo thời gian chỉ gồm 4 ngày, nên chưa đo được biến động giá dài hạn.

## 6. Notebook

[price_prediction_end_to_end.ipynb](../../src/notebook/predictionEDA/price_prediction_end_to_end.ipynb) là phần khám
phá: EDA, đặc trưng tiện ích, A/B Testing theo đề cương. Notebook này giữ cả các tin mà server bỏ (chung cư mini,
shophouse, đất nền dự án, pháp lý HĐMB hoặc không rõ). Vì vậy số liệu của notebook không so trực tiếp được với bảng
trên.

"Model A" ở bước 12 (Random Forest, target `giá/m²`) là mô hình của thí nghiệm A/B, không phải mô hình sản phẩm.
Đề cương ghi target là `giá`; lần chạy đầu làm đúng như vậy, sau đó đổi sang `giá/m²` (bước 12.3 của notebook).
