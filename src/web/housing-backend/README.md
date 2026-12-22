# housing-backend

API FastAPI cho hai chatbot, định giá và dashboard; đồng thời giữ model và migration của database.

```text
app/
├── api/deps.py, api/v1/   route: chat, catalog (tin, POI), price (form định giá), dashboard
├── core/config.py         cấu hình từ .env
├── db/models/             bảng SQLAlchemy (giải thích: docs/database.md)
├── repositories/          truy vấn DB đơn giản
├── schemas/               Pydantic vào/ra
└── services/
    ├── recommendation/    chat gợi ý
    ├── prediction/        chat dự đoán giá
    └── ...                bản đồ, địa điểm có tên, so giá tin rao, embedding, dashboard
migrations/                Alembic
scripts/                   nạp địa chỉ, chuyển dữ liệu cũ, train mô hình cục bộ
tests/                     recommend, prediction, dashboard
db/legacy/                 SQL cũ, chỉ tham khảo
```

Cách hoạt động: [chatbot.md](../../../docs/chatbot.md). Endpoint: [api.md](../../../docs/api.md).

## Chạy

Cần DB đang bật ([hướng dẫn](../../../docs/guides/setup-docker-postgres.md)) và `.env` copy từ `.env.example`.

```powershell
# tại thư mục gốc
$PY = (Resolve-Path .\.venv\Scripts\python.exe).Path
cd src\web\housing-backend
& $PY -m uvicorn app.main:app --port 8000        # http://127.0.0.1:8000/docs
& $PY -m pytest tests -m "not llm" -q            # không gọi OpenAI/Goong
```

## Đổi cấu trúc database

1. Sửa model trong `app/db/models/`.
2. `& $PY -m alembic revision --autogenerate --rev-id 0007 -m "them cot xyz"` (số kế tiếp trong `migrations/versions/`).
3. **Đọc lại file vừa sinh.** Alembic không nhận ra: đổi tên cột (nó xóa rồi thêm, mất dữ liệu; sửa thành `op.alter_column`),
   thay đổi hàm SQL hoặc cột `Computed` (tự viết `op.execute`).
4. `alembic upgrade head`, rồi `alembic check` phải in `No new upgrade operations detected.`

Cột `geom` do Postgres tự tính, không gán khi insert. `alembic.ini` chỉ chứa ký tự ASCII.

## Scripts

| Script | Việc |
|---|---|
| `seed_address.py` | Nạp bảng địa chỉ từ `data/address_data/`, chạy lại được |
| `migrate_legacy_data.py` | Chép tin, POI, nhãn quận từ DB `housing` cũ (chỉ đọc nguồn) |
| `fetch_bds_address.py` | Tải lại địa chỉ từ API batdongsan, chỉ khi thiếu file JSON |
| `train_price_model.py` | Train mô hình dự phòng `models/price_rf.joblib` khi không có Prediction Server |
| `import_universities.py` | Thêm trường ĐH/CĐ vào `pois`; thiếu file nguồn nên hiện không chạy được |
