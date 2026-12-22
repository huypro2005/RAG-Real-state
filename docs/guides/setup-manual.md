# Chạy từng dịch vụ trên Windows

Dùng khi cần gỡ lỗi từng phần. Chạy cả hệ thống một lệnh: [Docker Compose](../../README.md#chạy-bằng-docker).
Lệnh viết cho PowerShell, chạy tại **thư mục gốc**; `$PY` định nghĩa ở bước 1.

| Cần có | Dùng cho |
|---|---|
| Python 3.13, Node.js 18+, Docker Desktop | bắt buộc |
| Khóa OpenAI | chat hiểu câu |
| Khóa Goong | tọa độ từ địa chỉ; thiếu thì dùng tâm quận |
| Tài khoản Kaggle có GPU | xếp hạng theo ngữ nghĩa; thiếu thì xếp theo ngày đăng |
| Google Chrome | chỉ khi tự crawl |

## 1. Cài thư viện

```powershell
python -m venv .venv          # chỉ lần đầu
$PY = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $PY -m pip install -e src/web/housing-backend -r src/requirements.txt -r src/web/prediction_server/requirements.txt -r src/crawl/crawlProperties/requirements.txt
cd src\web\housing-frontend; npm install; cd ..\..\..
```

Không dùng `uv sync`/`uv add`/`uv run`: chúng gỡ các gói không khai báo trong `pyproject.toml`.

### Tạo file `.env`

```powershell
foreach ($dir in 'src/web/housing-backend', 'src/web/prediction_server', 'src/pipeline', 'src/web/housing-frontend') {
  if (-not (Test-Path "$dir/.env")) { Copy-Item "$dir/.env.example" "$dir/.env" }
}
```

| File | Cần điền |
|---|---|
| `src/web/housing-backend/.env` | `POSTGRES_PASSWORD`, `DATABASE_URL`, `OPENAI_API_KEY`, `GOONG_API_KEY`, `PREDICTION_SERVER_API_KEY` |
| `src/web/prediction_server/.env` | `DATABASE_URL`, `PREDICTION_SERVER_API_KEY` |
| `src/pipeline/.env` | `DATABASE_URL` |
| `src/web/housing-frontend/.env` | giữ mặc định |

- Ba `DATABASE_URL` cùng trỏ `localhost:5433/housing_dev`, cùng mật khẩu. Backend dùng `postgresql+asyncpg://`, hai nơi còn lại `postgresql://`.
- `PREDICTION_SERVER_API_KEY` tự đặt, hai nơi phải giống nhau.
- `EMBEDDING_API_URL`, `EMBEDDING_API_KEY` được điền tự động ở bước 6.

## 2. Bật database

[setup-docker-postgres.md](setup-docker-postgres.md) mục 1–3.

## 3. Nạp dữ liệu

[Khôi phục từ backup](setup-docker-postgres.md#4a-khôi-phục-từ-backup) rồi sang bước 7, hoặc
[dựng từ đầu](setup-docker-postgres.md#4b-dựng-từ-đầu) rồi làm tiếp bước 4.

## 4. Lấy tin đăng

Bỏ qua nếu đã có file trong `src\pipeline\input\`. Cách chạy: [crawler](../../src/crawl/crawlProperties/README.md).

## 5. Làm sạch và nạp tin vào DB

```powershell
& $PY -m src.pipeline --input src\pipeline\input\data.json src\pipeline\input\data14-11.json
```

Chạy lại không nhân đôi, không xóa tin cũ. Chi tiết và giao diện kéo thả: [pipeline](../../src/pipeline/README.md).

## 6. (Tuỳ chọn) Tạo embedding để gợi ý theo ngữ nghĩa

Đặt `KAGGLE_API_TOKEN` và `NGROK_AUTH_TOKEN` (auth token trên [dashboard ngrok](https://dashboard.ngrok.com/get-started/your-authtoken))
trong `.env` ở gốc, rồi:

```powershell
& $PY -m pip install "kaggle>=2.2.5,<3" six                      # chỉ lần đầu
& $PY -X utf8 src/notebook/kaggle/start_embedding_server.py      # bật GPU, tự ghi URL/key vào hai file .env
& $PY -m src.pipeline --embed-only                               # tạo embedding cho tin chưa có
```

Phiên Kaggle chạy tối đa một giờ (đổi bằng `--runtime <giây>`); mỗi phiên có URL mới nên phải khởi động lại backend. Nối lại phiên đang
chạy: `--attach <owner/notebook/version>`. Xong thì bấm **Stop session** trên Kaggle. Script chèn `NGROK_AUTH_TOKEN` vào bản notebook
đẩy lên Kaggle, và log có khóa API: luôn để notebook riêng tư.

## 7. Mô hình dự đoán giá

Prediction Server tự train khi DB có ít nhất 300 tin và tự retrain khi có thêm tin. Train tay mô hình dự phòng cho backend:

```powershell
cd src\web\housing-backend; $env:PYTHONPATH = '.'; & $PY scripts\train_price_model.py; cd ..\..\..
```

## 8. Chạy các dịch vụ

Mỗi dịch vụ một cửa sổ, đúng thứ tự, đặt lại `$PY` trong từng cửa sổ:

```powershell
& $PY -m uvicorn src.web.prediction_server.main:app --port 8100                  # http://localhost:8100/docs
cd src\web\housing-backend; & $PY -m uvicorn app.main:app --port 8000            # http://localhost:8000/docs
cd src\web\housing-frontend; npm run dev                                         # http://localhost:5173
```

Đổi `.env` thì khởi động lại dịch vụ đó. API của Prediction Server: [đặc tả](../tasks/prediction-server.md).

## Kiểm thử

Chạy từng dòng ở cửa sổ riêng cho nhanh:

```powershell
& $PY -m pytest src\tests -q                                                      # pipeline
& $PY -m pytest src\web\prediction_server\tests -q                                # Prediction Server
cd src\web\housing-backend; & $PY -m pytest tests -m "not llm" -q                 # backend, không gọi OpenAI
cd src\web\housing-frontend; npm test; npm run build                              # frontend
```

Một số test cần `housing_dev` và tự bỏ qua nếu không kết nối được.

## Sự cố

| Triệu chứng | Cách xử lý |
|---|---|
| `DLL load failed ... Application Control policy` | Windows chặn thư viện không chữ ký: [chạy bằng Docker](../../README.md#chạy-bằng-docker) |
| `relation "listings" does not exist` | DB còn trống: bước 3 |
| Lỗi Docker, mật khẩu, khôi phục | [Bảng sự cố database](setup-docker-postgres.md#sự-cố) |
