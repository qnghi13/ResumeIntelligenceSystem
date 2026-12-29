# Tiến độ

Cập nhật: 2026-12-29. File này được nạp vào mọi phiên, nên giữ ngắn. Chi tiết từng task ở `docs/plan.md`.

**Đang ở:** Task 2 xong, chờ người dùng duyệt để gộp `task-02-llm-client` vào `main`.
**Tiếp theo:** Task 3 (dữ liệu đợt 1). Task 4, 5, 7 không phụ thuộc Task 3, có thể làm trước nếu thiếu CV.

## Task

| # | Việc | Trạng thái |
|---|---|---|
| 1 | Khung bốn lệnh, Docker, CI | Xong |
| 2 | Lớp gọi LLM, đo giới hạn Groq | Chờ duyệt |
| 3 | Dữ liệu đợt 1, nhãn nháp | Chưa làm (cần U3) |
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
- [ ] U3: 8 mẫu công khai, 2 CV thật đã thay thông tin liên hệ, in và chụp 5 CV
- [ ] U4: kiểm nhãn đợt 1, dev trước
- [ ] U5: tạo repo GitHub, đăng nhập `gh`
- [ ] U6: đợt 2 (4 mẫu công khai, 2 CV thật)
- [ ] U7: chấm tay 20 câu
- [ ] U8: gửi email nộp bài

## Đang chờ hoặc cần biết

- Chờ công ty trả lời: ngôn ngữ của bộ test, API key của ai, máy chấm có internet không.
- CI chưa từng chạy vì chưa có repo GitHub.
- Các lệnh hiện là bản giả trong `ris/stubs.py`; task 6, 8, 9, 10 thay dần rồi xóa file.
- `job_description.md` là bản nháp do Claude viết, người dùng cần đọc và sửa.
- Máy chưa cài `gh`; cần cho U5.
- Chi phí API: tổng ghi trong `.ris/cost.jsonl` (sau Task 2: khoảng 0,006 USD).
