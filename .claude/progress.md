# Tiến độ

Cập nhật: 2026-12-30. File này được nạp vào mọi phiên, nên giữ ngắn. Chi tiết từng task ở `docs/plan.md`.

**Đang ở:** Task 1, 2, 3 đã duyệt và nằm trên `main`.
**Tạm dừng:** chờ người dùng báo mới bắt đầu Task 4 (yêu cầu 30/12).
**Tiếp theo:** Task 4. Làm hệ thống trước, trưa 31/12 mới quyết định có làm dữ liệu đợt 2 không. So tên phải bỏ qua hoa/thường vì vài mẫu in hoa tên.

## Task

| # | Việc | Trạng thái |
|---|---|---|
| 1 | Khung bốn lệnh, Docker, CI | Xong |
| 2 | Lớp gọi LLM, đo giới hạn Groq | Xong |
| 3 | Dữ liệu đợt 1, nhãn nháp | Xong (24 CV, 40 câu hỏi) |
| 4 | Chuẩn hóa, metric trích xuất | Chưa làm |
| 5 | Đọc trang | Chưa làm |
| 6 | `extract` | Chưa làm |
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
- [ ] U2: đồng ý của chủ CV cv_08, cv_16 (vào repo, gửi qua API: hỏi lại trước khi chạy cv_08 qua Groq, repo công khai hay không)
- [x] U3: đủ 24 CV. Người dùng xác nhận thông tin liên hệ trên cv_08, 16, 21 đã được thay
- [ ] U4: kiểm nhãn đợt 1. Đã kiểm xong 40 câu hỏi (30/12, không phải sửa); chờ xác nhận `ie_gold.json`
- [x] U5: tạo repo GitHub, đăng nhập `gh`
- [ ] U6: đợt 2 (4 mẫu công khai, 2 CV thật)
- [ ] U7: chấm tay 20 câu
- [ ] U8: gửi email nộp bài

## Đang chờ hoặc cần biết

- Chờ công ty trả lời: ngôn ngữ của bộ test, API key của ai, máy chấm có internet không.
- Các lệnh hiện là bản giả trong `ris/stubs.py`; task 6, 8, 9, 10 thay dần rồi xóa file.
- `job_description.md` là bản nháp do Claude viết, người dùng cần đọc và sửa.
- Chi phí API: tổng ghi trong `.ris/cost.jsonl` (sau Task 2: khoảng 0,006 USD).
- Khi thêm CV mới: chạy `uv run python -m tools.build_dataset`, rồi soát lại các câu hỏi "những ứng viên nào..." vì đáp án có thể đổi.
- Ảnh chụp thật lưu nằm ngang, xoay bằng cờ EXIF (cv_11): Task 5 phải xoay theo cờ này trước khi gửi model.
- PDF scan bằng iPhone có trang rất lớn (cv_06: 2175 × 3082 pt): Task 5 phải giới hạn số pixel khi render, không chỉ đặt DPI.
- cv_02 có dấu tiếng Việt vẽ rời: xem D19 trước khi làm Task 5.
