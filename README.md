# Multi-Agent RAG and Prediction for Housing Prices

Chatbot tư vấn bất động sản **TP.HCM (địa giới cũ, trước sáp nhập 2025)** từ tin đăng batdongsan.com.vn.
Hai chế độ trên cùng một dữ liệu:

- **Gợi ý (RAG):** lọc cứng bằng SQL + PostGIS, xếp hạng bằng vector (bge-m3) và từ khóa, trả Top 5 kèm bản đồ.
- **Dự đoán giá:** mô hình học máy ước tính giá rao bán/m² từ loại nhà, quận, diện tích, vị trí.

> Giá dự đoán là giá rao bán tham khảo, không phải giá giao dịch, không phải tư vấn pháp lý/tài chính.

```text
batdongsan ─crawl─► data.json ─pipeline─► PostgreSQL (Docker: PostGIS + pgvector)
                                              ▲                    ▲
        Kaggle (embedding bge-m3) ──embed─────┘                    │
 Frontend (React) ◄─► Backend (FastAPI) ──► OpenAI · Goong         │
                         └──► Prediction Server (FastAPI) ─────────┘  (nạp tin, tự retrain, dự đoán)
```

LLM chỉ **hiểu câu**; câu trả lời do code dựng từ số liệu thật. Chi tiết: [docs/chatbot.md](docs/chatbot.md),
[docs/architecture.md](docs/architecture.md).

<details>
<summary>Ảnh giao diện</summary>

![Chat gợi ý và bản đồ](docs/images/chat-light.png)
![Dashboard mô hình](docs/images/dashboard-light.png)

(Ảnh chat chụp với dữ liệu mẫu của mock server; ảnh dashboard là dữ liệu thật.)
</details>

## Chạy bằng Docker

Cần Docker Desktop, [các file `.env` theo từng dịch vụ](docs/guides/setup-manual.md#tạo-file-env) và [dữ liệu trong `housing_dev`](docs/guides/setup-docker-postgres.md#4-nạp-dữ-liệu-chọn-một-trong-hai-đường).
Để bật GPU Kaggle tự động, đặt `KAGGLE_API_TOKEN` và `NGROK_AUTH_TOKEN` (auth token trên dashboard ngrok) trong file `.env` ở
gốc dự án hoặc trong biến môi trường.

```powershell
# tại thư mục gốc dự án
docker compose up -d --build --wait
```

| Service | Địa chỉ | Ghi chú |
|---|---|---|
| Web (frontend) | http://localhost:8080 | nginx, chuyển `/api` sang backend |
| Backend | http://localhost:8000/docs | đọc `src/web/housing-backend/.env` |
| Prediction Server | http://localhost:8100/docs | đọc `src/web/prediction_server/.env`, mô hình ở `models/` |
| Giao diện pipeline | http://localhost:8200 | đọc `src/pipeline/.env`, lịch sử ở `output/pipeline_runs/` |
| PostgreSQL | `localhost:5433` | container `housing-postgres`, volume cũ giữ nguyên |

- Dữ liệu trong volume còn nguyên khi `docker compose down`. Sửa code thì chạy lại lệnh trên. Xem log: `docker compose logs -f backend`.
- `migrate` đưa schema lên bản mới nhất rồi thoát, nên thấy `Exited (0)` là đúng.
- Có `KAGGLE_API_TOKEN` và `NGROK_AUTH_TOKEN`: service `embedding` tự bật GPU Kaggle, mở API qua ngrok và chuyển URL/key cho backend,
  pipeline. Thiếu `NGROK_AUTH_TOKEN` thì service này dừng báo lỗi. Mỗi phiên tối đa một giờ, hết thì
  chạy lại lệnh trên. Không có token: dùng `EMBEDDING_API_*` trong `.env` từng dịch vụ, để trống thì tin xếp theo ngày đăng.
- `DATABASE_URL` trong `.env` giữ `localhost:5433`; Docker tự đổi thành `db:5432`.

## Tìm mã nguồn và tài liệu

| Thành phần | Mã nguồn | Hướng dẫn |
|---|---|---|
| Chatbot và API | [Backend](src/web/housing-backend/) | [Chatbot](docs/chatbot.md) · [API](docs/api.md) |
| Web | [Frontend](src/web/housing-frontend/) | [Chạy frontend](src/web/housing-frontend/README.md) |
| Dự đoán giá | [Prediction Server](src/web/prediction_server/) | [Thiết kế Prediction Server](docs/tasks/prediction-server.md) |
| Nạp tin và tạo embedding | [Pipeline](src/pipeline/) · [Kaggle](src/notebook/kaggle/) | [Chạy pipeline](src/pipeline/README.md) |
| Thu thập tin đăng | [Crawler](src/crawl/crawlProperties/) | [Hướng dẫn crawler](src/crawl/crawlProperties/README.md) |

Xem [mục lục tài liệu](docs/README.md) để tìm hướng dẫn chạy thủ công, kiểm thử, cơ sở dữ liệu và tiến độ đồ án.

## Nguyên tắc dữ liệu

- Phạm vi: TP.HCM cũ, không mở rộng sang Bình Dương, Bà Rịa – Vũng Tàu.
- Không suy đoán dữ liệu (không tự map địa chỉ cũ → mới, không tự điền trường thiếu); lưu dữ liệu gốc nguyên văn.
- Không commit: `.env`, dữ liệu crawl, `models/`, file dump trong `backup/`.
