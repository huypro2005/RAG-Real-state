"""Hằng số dùng chung của mode dự đoán giá: model, geocoder, text và script train."""

CENTER = (10.7769, 106.7009)  # Nhà thờ Đức Bà
# Khung địa giới TP.HCM cũ: MỘT nguồn cho cả lọc dữ liệu train lẫn chấp nhận điểm Goong/toạ độ.
# Đây là điểm DUY NHẤT khác retrain.py của đồ án 1 (gốc: lat 10,38-11,10, lon 106,1-106,8 làm mất
# ~2.700 dòng thuộc Quận 9 đông, Thủ Đức và Cần Giờ; đã kiểm tra nhãn quận của chúng đều hợp lệ).
HCM_LAT, HCM_LON = (10.37, 11.17), (106.35, 107.03)

# Tham số ExtraTrees đã chốt (RandomizedSearchCV 20 lần, CV 5 fold, 22/12/2026), MỘT nguồn cho
# Prediction Server và script train dự phòng.
# Lý do chọn: docs/reports/bao-cao-mo-hinh-du-doan-gia.md
EXTRA_TREES_PARAMS = {"n_estimators": 400, "min_samples_leaf": 2, "max_depth": 20}

# Mã loại nhà đất của đồ án 1 (các loại 1, 5, 6 đã bị loại khỏi dữ liệu train)
PROPERTY_TYPES = {
    "căn hộ chung cư": 0, "nhà riêng": 2, "nhà biệt thự, liền kề": 3,
    "nhà mặt phố": 4, "bán đất": 7,
}
PROPERTY_PHRASES = {  # cách gọi trong câu trả lời
    0: "căn hộ chung cư", 2: "nhà riêng", 3: "nhà biệt thự/liền kề", 4: "nhà mặt phố", 7: "lô đất",
}
APARTMENT, LAND = 0, 7
# Trường tuỳ chọn mà model dùng theo loại, xếp theo thứ tự nên hỏi: chung cư chỉ phòng ngủ,
# đất chỉ mặt tiền, nhà mặt phố hỏi mặt tiền trước, nhà riêng/biệt thự hỏi số tầng trước
OPTIONAL_FIELDS = ("bedrooms", "frontage", "floors")
_HOUSE_FIELDS = ("floors", "bedrooms", "frontage")
OPTIONALS_BY_TYPE = {  # 2 nhà riêng, 3 biệt thự/liền kề, 4 nhà mặt phố
    APARTMENT: ("bedrooms",), 2: _HOUSE_FIELDS, 3: _HOUSE_FIELDS,
    4: ("frontage", "floors", "bedrooms"), LAND: ("frontage",),
}
# Biên hợp lệ (nhỏ nhất, lớn nhất, nhãn, đơn vị); ngoài biên thì hỏi lại, không đoán
BOUNDS = {
    "area": (10, 2000, "Diện tích", "m²"),
    "floors": (1, 20, "Số tầng", "tầng"),
    "bedrooms": (0, 20, "Số phòng ngủ", "phòng"),
    "frontage": (1, 50, "Mặt tiền", "m"),
}
FIELD_LABELS = {"property_type": "loại nhà", "district": "quận", "ward": "khu vực",
                "address": "địa chỉ", "area": "diện tích", "frontage": "mặt tiền",
                "bedrooms": "phòng ngủ", "floors": "số tầng"}
SOURCE_NOTES = {
    "goong": "tọa độ lấy từ địa chỉ qua Goong",
    "district_centroid": "không xác định được địa chỉ cụ thể, dùng tâm quận",
    "ward_centroid": "không xác định được địa chỉ cụ thể, dùng tâm phường",
    "user": "tọa độ do người dùng chọn",
}
