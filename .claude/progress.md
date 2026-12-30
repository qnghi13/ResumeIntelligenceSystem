# Tiến độ

Cập nhật: 2026-12-30. File này được nạp vào mọi phiên, nên giữ ngắn. Chi tiết từng task ở `docs/plan.md`.

**Đang ở:** Task 1 đến 5 đã duyệt và nằm trên `main`. Task 6 xong trên nhánh `task-06-extract`, chờ duyệt.
**Tiếp theo:** Task 7. Làm hệ thống trước, trưa 31/12 mới quyết định có làm dữ liệu đợt 2 không. So tên phải bỏ qua hoa/thường vì vài mẫu in hoa tên.

## Task

| # | Việc | Trạng thái |
|---|---|---|
| 1 | Khung bốn lệnh, Docker, CI | Xong |
| 2 | Lớp gọi LLM, đo giới hạn Groq | Xong |
| 3 | Dữ liệu đợt 1, nhãn nháp | Xong (24 CV, 40 câu hỏi) |
| 4 | Chuẩn hóa, metric trích xuất | Xong |
| 5 | Đọc trang | Xong |
| 6 | `extract` | Xong, chờ duyệt (F1 tạm trên dev: 0,991, đã chỉnh prompt theo dev) |
| 7 | Metric truy xuất, hỏi đáp | Chưa làm |
| 8 | `index` | Chưa làm |
| 9 | `ask` | Chưa làm |
| 10 | `eval` | Chưa làm |
| 11 | Baseline dev, phân tích lỗi | Chưa làm (cần U4 phần dev) |
| 12 | Thí nghiệm Task 2 | Chưa làm |
| 13 | Đợt 2, khóa test | Chưa làm (cần U4 phần test, U6) |
| 14 | Chạy test, kiểm chứng LLM chấm | Chưa làm (cần U7) |
| 15 | Báo cáo | Chưa làm |
| 16 | Kiểm tra bản clone sạch, nộp | Chưa làm |

## Việc của người dùng

- [x] U1: key Groq trong `.env`
- [x] U2: chủ CV cv_08 và cv_16 đồng ý cho dùng CV và gửi qua API (người dùng xác nhận 30/12)
- [x] U3: đủ 24 CV. Người dùng xác nhận thông tin liên hệ trên cv_08, 16, 21 đã được thay
- [x] U4: kiểm nhãn đợt 1: 40 câu hỏi và `ie_gold.json` (30/12)
- [x] U5: tạo repo GitHub, đăng nhập `gh`
- [ ] U6: đợt 2 (4 mẫu công khai, 2 CV thật)
- [ ] U7: chấm tay 20 câu
- [ ] U8: gửi email nộp bài

## Đang chờ hoặc cần biết

- Chờ công ty trả lời: ngôn ngữ của bộ test, API key của ai, máy chấm có internet không.
- Các lệnh hiện là bản giả trong `ris/stubs.py`; task 8, 9, 10 thay dần rồi xóa file.
- `job_description.md` là bản nháp do Claude viết, người dùng cần đọc và sửa.
- Chi phí API: tổng ghi trong `.ris/cost.jsonl` (sau Task 6: khoảng 0,10 USD).
- Khi thêm CV mới: chạy `uv run python -m tools.build_dataset`, rồi soát lại các câu hỏi "những ứng viên nào..." vì đáp án có thể đổi.
- Lỗi trích xuất còn lại trên dev, để dành cho Task 11: đề mục nhóm kỹ năng ở cột bên bị tính là kỹ năng (cv_02, 12), IELTS ở mục ngoại ngữ bị sót (cv_12), vision tự sửa lỗi chính tả và đọc "Cảng" thành "Công" (cv_08). Đổi một chỗ xuống dòng trong prompt cũng làm F1 dao động khoảng 0,003.
- Cần người dùng xem: cv_04 in "Riverbend Professional Track" dưới chứng chỉ đầu tiên, nhãn đang để `issuer` là `null`.
