# Kiến trúc hệ thống

Một nguồn tin đăng phục vụ hai nhu cầu: gợi ý nhà (RAG) và dự đoán giá rao bán.

```text
batdongsan ─crawler─► data.json ─pipeline─► PostgreSQL (PostGIS + pgvector) ◄── Prediction Server (8100)
                                  │ embedding        ▲                                ▲ train, /predict
                                  ▼                  │ SQL, vector                    │
                              Kaggle bge-m3 ◄── Backend FastAPI (8000) ───────────────┘
                                                     ▲        │ OpenAI (hiểu câu), Goong (tọa độ)
                                                     └── Frontend React (chat, định giá, dashboard)
```

| Thành phần | Vai trò | Code |
|---|---|---|
| Crawler | Lấy link và chi tiết tin, ghi JSON Lines | `src/crawl/crawlProperties/` |
| Pipeline | Làm sạch, bỏ trùng, nạp `listings`, nối địa chỉ, đếm tiện ích quanh nhà, tạo embedding | `src/pipeline/` |
| PostgreSQL | Lọc điều kiện cứng, truy vấn khoảng cách, lưu vector | [database.md](database.md) |
| Backend | Hai chatbot, API tra cứu, bản đồ, định giá bằng form | [chatbot.md](chatbot.md), [api.md](api.md) |
| Prediction Server | Dự đoán giá; tự retrain khi đủ tin mới, thử nhiều mô hình, chỉ kích hoạt model tốt hơn, có rollback | [prediction-server.md](tasks/prediction-server.md) |
| Kaggle | Chạy bge-m3 trên GPU, mở API qua Cloudflare Tunnel | `src/notebook/kaggle/` |

## Khi một phần bị lỗi

| Mất | Hệ thống vẫn làm được |
|---|---|
| Kaggle | Gợi ý đúng điều kiện cứng, xếp theo ngày đăng (`degraded`) |
| Prediction Server | Backend dùng mô hình cục bộ `models/price_rf.joblib`, kèm cảnh báo |
| Goong | Dùng tâm các tin trong quận, câu trả lời ghi rõ |
| OpenAI | Chat trả 503; trang Định giá và Dashboard vẫn chạy |

## Nguyên tắc

- Mỗi nhu cầu tự quyết điều kiện dữ liệu: train cần giá và diện tích; gợi ý mặc định chỉ lấy tin còn hạn. Không xóa tin cũ.
- Giá là đích dự đoán, không dùng giá hay giá/m² làm đặc trưng.
- Không suy ra địa chỉ mới từ địa chỉ cũ.
