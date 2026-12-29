# Tiến độ

Cập nhật: 2026-12-29. File này được nạp vào mọi phiên, nên giữ ngắn. Chi tiết từng task ở `docs/plan.md`.

**Đang ở:** Task 3, phần của Claude xong trên nhánh `task-03-dataset`, chờ duyệt.
**Tạm dừng:** người dùng xác nhận 3 CV còn lại (cv_08, 16, 21) và kiểm nhãn rồi mới gộp nhánh và làm tiếp (yêu cầu 29/12).
**Tiếp theo:** Task 4, sau khi có đủ CV và nhãn. So tên phải bỏ qua hoa/thường vì vài mẫu in hoa tên.

## Task

| # | Việc | Trạng thái |
|---|---|---|
| 1 | Khung bốn lệnh, Docker, CI | Xong |
| 2 | Lớp gọi LLM, đo giới hạn Groq | Xong |
| 3 | Dữ liệu đợt 1, nhãn nháp | 21/24 CV, chờ duyệt; 3 CV còn lại chờ xác nhận |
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
- [ ] U2: đồng ý của chủ CV (vào repo, gửi qua API, repo công khai hay không)
- [ ] U3: đã nhận đủ file. cv_08, cv_16, cv_21 đã có file và nhãn nháp ở `.ris/pending/`, chờ xác nhận số điện thoại, email, địa chỉ không phải của người thật
- [ ] U4: kiểm nhãn đợt 1, dev trước
- [x] U5: tạo repo GitHub, đăng nhập `gh`
- [ ] U6: đợt 2 (4 mẫu công khai, 2 CV thật)
- [ ] U7: chấm tay 20 câu
- [ ] U8: gửi email nộp bài

## Đang chờ hoặc cần biết

- Chờ công ty trả lời: ngôn ngữ của bộ test, API key của ai, máy chấm có internet không.
- Các lệnh hiện là bản giả trong `ris/stubs.py`; task 6, 8, 9, 10 thay dần rồi xóa file.
- `job_description.md` là bản nháp do Claude viết, người dùng cần đọc và sửa.
- Chi phí API: tổng ghi trong `.ris/cost.jsonl` (sau Task 2: khoảng 0,006 USD).
- Khi thêm CV mới: chạy `uv run python -m tools.build_dataset`, rồi soát lại các câu hỏi "những ứng viên nào..." vì đáp án có thể đổi. cv_16 là CV tiếng Anh, khác kế hoạch: khi thêm phải đổi `vi` thành `en` trong `tools/dataset.py`. Khi thêm cv_21, đáp án t09 (Docker) phải có thêm Nghiêm Tuấn An.
- Ảnh chụp thật lưu nằm ngang, xoay bằng cờ EXIF (cv_11): Task 5 phải xoay theo cờ này trước khi gửi model.
- PDF scan bằng iPhone có trang rất lớn (cv_06: 2175 × 3082 pt): Task 5 phải giới hạn số pixel khi render, không chỉ đặt DPI.
- cv_02 có dấu tiếng Việt vẽ rời: xem D19 trước khi làm Task 5.
