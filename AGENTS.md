# AGENTS.md — Bản đồ dự án cho AI

Đồ án: chatbot tư vấn bất động sản **TP.HCM cũ** (trước sáp nhập 2025), dữ liệu tin đăng batdongsan.com.vn.
Hai chức năng dùng chung dữ liệu: **gợi ý nhà (RAG)** và **dự đoán giá**.

Đọc file này, rồi [STATUS.md](docs/tasks/STATUS.md) (việc đang dở), rồi chỉ mở tài liệu cần cho task.

## 1. Tài liệu

| Muốn biết | Đọc |
|---|---|
| Mục lục đầy đủ | [docs/README.md](docs/README.md) |
| Đề tài, phạm vi | [DoAn2.md](DoAn2.md) |
| Kiến trúc, quy ước dữ liệu | [architecture.md](docs/architecture.md), [data-contract.md](docs/data-contract.md) |
| Chatbot; cách gọi API | [chatbot.md](docs/chatbot.md), [api.md](docs/api.md) |
| Bảng/cột database | [database.md](docs/database.md) |
| Chạy toàn hệ thống / từng dịch vụ / DB / backup | [README.md](README.md), [setup-manual.md](docs/guides/setup-manual.md), [setup-docker-postgres.md](docs/guides/setup-docker-postgres.md), [backup](backup/README.md) |
| Crawler, pipeline | [crawler](src/crawl/crawlProperties/README.md), [pipeline](src/pipeline/README.md) |
| Cấu trúc HTML batdongsan | `src/crawl/crawlProperties/analysis/*.md` |
| Spec và tiêu chí nghiệm thu | `docs/tasks/*.md` |

## 2. Code

```text
data/address_data/            địa chỉ batdongsan (nguồn chuẩn của bảng địa chỉ)
src/crawl/crawlProperties/    crawler tin đăng (Selenium)
src/crawl/dataUltilities/     CSV tiện ích: trường, bệnh viện, chợ
src/pipeline/                 làm sạch → nạp DB → embedding; giao diện web cổng 8200
src/web/housing-backend/      FastAPI + model DB + migration Alembic, cổng 8000
src/web/prediction_server/    FastAPI dự đoán giá, tự retrain, cổng 8100
src/web/housing-frontend/     React + Vite
src/notebook/                 EDA, thí nghiệm mô hình; kaggle/ = server embedding bge-m3
src/tests/                    test của pipeline
models/, backup/, output/     mô hình, dump DB, kết quả chạy (không commit)
tools/                        script POI của thiết kế DB cũ (lỗi thời, không dùng)
```

## 3. Môi trường

- Windows 11, Bash (Git Bash) và PowerShell. Git Bash cần `MSYS_NO_PATHCONV=1` trước `docker exec`/`docker cp` có đường dẫn `/tmp/...`.
- Python: `.venv/Scripts/python.exe` ở gốc. **Không dùng `uv run`/`uv sync`/`uv add`** (làm mất gói). Lint: `uvx ruff check <file>`.
- DB: container `housing-postgres`, cổng **5433**, user `postgres`. Vào psql: `docker exec housing-postgres psql -U postgres -d housing_dev`.
  `housing_dev` = DB làm việc; `housing` = DB cũ, **chỉ đọc, không được phá**. Postgres trên Windows (cổng 5432) không dùng.
- Mỗi thành phần có `.env` riêng (mẫu: `.env.example`): pipeline, backend, prediction server, frontend.
  `PREDICTION_SERVER_API_KEY` của backend và prediction server phải trùng. `.env` gốc chỉ chứa `KAGGLE_API_TOKEN` và `NGROK_AUTH_TOKEN`.
- Alembic chạy trong `src/web/housing-backend/`: `../../../.venv/Scripts/python.exe -m alembic upgrade head`.
- Smart App Control có thể chặn `.pyd` (`asyncpg`, `scikit-learn`) khi chạy trực tiếp trên Windows: dùng Docker.

## 4. Nguyên tắc

- **Đơn giản, đúng đề tài.** Không lưu `raw_record`, `source_file`, hash file, JSON nguyên bản ghi trong DB.
- **Không suy đoán dữ liệu.** Không tự map địa chỉ cũ → mới, không tự điền field thiếu.
- **Giữ chữ gốc khi lưu** (`8,6 tỷ`, `Quận 2`); chuẩn hóa là việc của pipeline.
- **LLM chỉ hiểu câu**; code quyết định và viết câu trả lời từ số liệu thật.
- Chỉ TP.HCM cũ; không mở rộng sang Bình Dương, Bà Rịa – Vũng Tàu.
- Viết code và tài liệu theo skill [clean-python-backend](.claude/skills/clean-python-backend/SKILL.md).
- Không commit, không gọi API ngoài/chạy lệnh tốn tiền khi người dùng chưa yêu cầu.

## 5. Quy trình nhiều agent (`.claude/agents/`)

Tính năng lớn có spec `docs/tasks/<tên>.md` kèm mã tiêu chí. Chỉ chạy khi người dùng yêu cầu:

```text
db-coder (code theo spec) → db-reviewer (chấm PASS/FAIL theo mã) → FAIL thì gửi lại db-coder, tối đa 3 vòng → báo người dùng
```

`query-tester`: 50 kịch bản hội thoại của chat gợi ý. `doc-reviewer`: phản biện tài liệu nghiên cứu.
