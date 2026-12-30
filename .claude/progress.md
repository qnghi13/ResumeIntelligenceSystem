# Tiến độ

Cập nhật: 2026-12-30. File này được nạp vào mọi phiên, nên giữ ngắn. Chi tiết từng task ở `docs/plan.md`.

**Đang ở:** Task 1 đến 9 đã duyệt và nằm trên `main`. Bộ dev 40 câu (D51) xong trên nhánh `task-10-dev-questions`, chờ người dùng kiểm d21 đến d29.
**Tiếp theo:** Task 10. Làm hệ thống trước, trưa 31/12 mới quyết định có làm dữ liệu đợt 2 không.

## Task

| # | Việc | Trạng thái |
|---|---|---|
| 1 | Khung bốn lệnh, Docker, CI | Xong |
| 2 | Lớp gọi LLM, đo giới hạn Groq | Xong |
| 3 | Dữ liệu đợt 1, nhãn nháp | Xong (24 CV, 40 câu hỏi, sau đó dev lên 40 câu) |
| 4 | Chuẩn hóa, metric trích xuất | Xong |
| 5 | Đọc trang | Xong |
| 6 | `extract` | Xong (F1 tạm trên dev: 0,991, đã chỉnh prompt theo dev) |
| 7 | Metric truy xuất, hỏi đáp | Xong |
| 8 | `index` | Xong (tạm trên dev: Recall@3 0,854, MRR 0,919, context_recall 0,838) |
| 9 | `ask` | Xong (baseline tạm trên 20 câu dev cũ, đã chỉnh prompt theo dev: đúng 19/20, đúng một phần 1; 42/42 trích dẫn đúng; từ chối đúng 4/4) |
| 10 | `eval` | Chưa làm |
| 11 | Baseline dev, phân tích lỗi | Chưa làm (cần U4 phần dev) |
| 12 | Thí nghiệm Task 2 | Chưa làm |
| 13 | Đợt 2, khóa test | Chưa làm (thêm 20 câu test: 11 `multi`, 5 `compare`, 4 `jd`; cần U4 phần test, U6) |
| 14 | Chạy test, kiểm chứng LLM chấm | Chưa làm (cần U7) |
| 15 | Báo cáo | Chưa làm |
| 16 | Kiểm tra bản clone sạch, nộp | Chưa làm |

## Việc của người dùng

- [x] U1: key Groq trong `.env`
- [x] U2: chủ CV cv_08 và cv_16 đồng ý cho dùng CV và gửi qua API (người dùng xác nhận 30/12)
- [x] U3: đủ 24 CV. Người dùng xác nhận thông tin liên hệ trên cv_08, 16, 21 đã được thay
- [x] U4: kiểm nhãn đợt 1: 40 câu hỏi và `ie_gold.json` (30/12)
- [ ] U4b: kiểm 9 câu dev mới d21 đến d29; chốt `job_description.md` (d15, d16, d26 đến d29 dựa vào file này)
- [x] U5: tạo repo GitHub, đăng nhập `gh`
- [ ] U6: đợt 2 (4 mẫu công khai, 2 CV thật)
- [ ] U7: chấm tay 20 câu
- [ ] U8: gửi email nộp bài

## Đang chờ hoặc cần biết

- Chờ công ty trả lời: ngôn ngữ của bộ test, API key của ai, máy chấm có internet không.
- `eval` còn là bản giả trong `ris/stubs.py`; Task 10 thay rồi xóa file. `eval` phải truyền `today` cố định (D46), lấy `ranked` từ `hits` và `context` từ `AnswerTrace.context` (D44).
- `job_description.md` là bản nháp do Claude viết, người dùng cần đọc và sửa.
- Chi phí API: tổng ghi trong `.ris/cost.jsonl` (sau Task 9: khoảng 1,33 USD).
- Khi thêm CV mới: chạy `uv run python -m tools.build_dataset`, rồi soát lại các câu hỏi "những ứng viên nào..." vì đáp án có thể đổi.
- Hai biến thể của `ask` đã viết sẵn cho Task 12 (D47). 11 câu m02 đến m15 đã được người dùng kiểm (30/12).
- Truy xuất tạm trên 15 câu m01 đến m15 (trước khi bỏ 4 câu): Recall@3 0,267, MRR 0,467, context_recall 0,244 (`groups_full_text`: 0,967). Đã kiểm, không phải lỗi đo: truy vấn tiếng Việt do LLM viết thêm kéo về CV tiếng Việt, nên "PostgreSQL" trượt cả hai CV có đúng từ đó. Để Task 11, 12 xem xét (`hybrid`, cách gộp nhiều truy vấn).
- Lỗi trích xuất còn lại trên dev, để dành cho Task 11: đề mục nhóm kỹ năng ở cột bên bị tính là kỹ năng (cv_02, 12), IELTS ở mục ngoại ngữ bị sót (cv_12), vision tự sửa lỗi chính tả và đọc "Cảng" thành "Công" (cv_08). Đổi một chỗ xuống dòng trong prompt cũng làm F1 dao động khoảng 0,003.
