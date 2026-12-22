---
name: clean-python-backend
description: Use when writing, changing or reviewing Python code or Markdown docs in this repo (FastAPI backend, prediction server, pipeline, crawler, docs), so code stays small and docs stay short. Dùng khi viết, sửa, review code Python hoặc tài liệu của dự án.
---

# Code và tài liệu gọn, dễ đọc

Mục tiêu: code như một người cẩn thận tự viết, tài liệu đọc một lần là hiểu. `AGENTS.md` thắng nếu mâu thuẫn.

## Cách làm việc

1. **Tính năng mới:** nêu kế hoạch 3–6 dòng (file nào đổi, logic đặt ở đâu, vì sao), chờ người dùng đồng ý. Sửa nhỏ thì làm luôn.
2. **Đọc trước khi viết:** theo tên gọi và mẫu có sẵn; tìm hàm có sẵn trước khi viết hàm mới.
3. **Bước nhỏ:** mỗi lần một việc, không tiện tay sửa lan.
4. **Logic lõi:** đề nghị chỉ viết test và chữ ký hàm để người dùng tự viết thân hàm, rồi review.
5. **Xong việc:** tóm tắt đã đổi gì, vì sao, đã chạy kiểm tra nào và kết quả thật.

## Phân tầng (FastAPI)

| Tầng | Ở đâu | Chỉ làm |
|---|---|---|
| API | `app/api/v1/` | nhận input, gọi một service/repository, đổi lỗi nghiệp vụ thành mã HTTP |
| Service | `app/services/` | nghiệp vụ; không import `app.api` |
| Repository | `app/repositories/` | truy vấn DB đơn giản, trả dữ liệu |
| Model, schema | `app/db/models/`, `app/schemas/` | bảng SQLAlchemy; Pydantic vào/ra |

- Tạo đối tượng dùng chung ở `app/api/deps.py`, cấu hình ở `app/core/config.py` (đọc từ `.env`).
- Mỗi dịch vụ ngoài (OpenAI, Goong, Kaggle, Prediction Server) có đúng một client để test thay bằng bản giả.
- Hàm `async` không gọi việc chặn (sklearn, httpx đồng bộ): dùng `run_in_threadpool`.

## Viết code

- Một class gọn cho một việc, mỗi phương thức là **một bước nghiệp vụ**. Không rải hàm 1–3 dòng dùng đúng một lần.
- Tách hàm khi: có tên nghiệp vụ rõ, dùng ở nhiều nơi, hoặc cần test riêng. Không thì để tại chỗ kèm một dòng comment.
- Trả về sớm thay vì lồng nhiều `if`. Dữ liệu bảng: xử lý theo cột bằng pandas, luật viết thành bảng `tên → điều kiện`.
- Ngưỡng, hằng số đặt tên ở đầu class/module. Type hint đủ. Comment tiếng Việt, nói **vì sao**.
- Raise lỗi cụ thể, bắt ở tầng API. `except Exception` chỉ ở biên (job nền, dự phòng khi dịch vụ ngoài lỗi) và phải ghi log hoặc báo lỗi.

Không viết: code bị comment, tham số không dùng, hàm "để sau này", hàm chỉ gọi lại một hàm khác, kiểm tra điều không thể xảy ra,
file `utils.py` chứa đủ thứ, class có tham số `None` vì ghép hai việc khác nhau.

## Viết tài liệu

| Loại | Tối đa |
|---|---|
| `README.md` gốc, `AGENTS.md`, `STATUS.md` | 100 dòng |
| Tài liệu khác (hướng dẫn, tra cứu, README của thư mục) | 150 dòng |
| Spec đang làm, báo cáo đã nộp, đề cương | không giới hạn, nhưng không chép lại ở nơi khác |

- Giới hạn để giữ một chủ đề mỗi file, không phải để nhồi dòng dài. Dài hơn thì cắt phần lặp trước, rồi mới tách file.
- Mỗi sự thật ở **một nơi**, nơi khác để link. Không chép lại thứ đọc được từ code, `--help` hay Swagger.
- Câu đầu nói file này để làm gì. Lệnh phải chạy được nguyên văn. Đường dẫn phải tồn tại.
- Không ghi nhật ký làm việc, số dòng code, số test đang xanh: những thứ này nằm trong git.
- Việc xong thì xóa spec sau khi chép quyết định còn hiệu lực sang tài liệu chính. Thêm/xóa file thì sửa `docs/README.md`.

## Kiểm tra trước khi báo xong

1. Test tương ứng ([lệnh](../../../docs/guides/setup-manual.md#kiểm-thử)), `uvx ruff check <file đã sửa>`.
2. Đổi hành vi thì có test mới, tên test mô tả hành vi.
3. Logic có nằm ngoài tầng API? Có trùng lặp, code chết, lỗi bị nuốt? Diff còn nhỏ hơn được không?
4. Tài liệu nhắc tới phần vừa đổi còn đúng không, link còn chạy không?
