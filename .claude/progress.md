# Tiến độ

Cập nhật: 2026-12-31. File này được nạp vào mọi phiên, nên giữ ngắn. Chi tiết từng task ở `docs/plan.md`.

**Đang ở:** Task 1 đến 15 đã nằm trên `main` (gộp và push 30/12). Bản nộp là `full_text` (D68, D70). Nộp bằng repo này, không tạo repo mới (D54).
**Tiếp theo:** Task 16. Người dùng đọc `REPORT.md`, `AI_USAGE.md` (đang cùng sửa báo cáo từng phần). Repo đang riêng tư: mời tài khoản công ty; chỉ công khai khi chủ cv_08 và cv_16 đồng ý. Không chạy lại `eval` hay sửa hệ thống trước khi nộp; nếu chạy lại thì chạy `python -m tools.report_tables`.

## Task

| # | Việc | Trạng thái |
|---|---|---|
| 1 | Khung bốn lệnh, Docker, CI | Xong |
| 2 | Lớp gọi LLM, đo giới hạn Groq | Xong |
| 3 | Dữ liệu đợt 1, nhãn nháp | Xong (24 CV, 80 câu hỏi: 40 dev, 40 test) |
| 4 | Chuẩn hóa, metric trích xuất | Xong |
| 5 | Đọc trang | Xong |
| 6 | `extract` | Xong (F1 tạm trên dev: 0,991, đã chỉnh prompt theo dev) |
| 7 | Metric truy xuất, hỏi đáp | Xong |
| 8 | `index` | Xong (tạm trên dev: Recall@3 0,854, MRR 0,919, context_recall 0,838) |
| 9 | `ask` | Xong (baseline tạm trên 20 câu dev cũ, đã chỉnh prompt theo dev: đúng 19/20, đúng một phần 1; 42/42 trích dẫn đúng; từ chối đúng 4/4) |
| 10 | `eval` | Xong (tạm trên dev, hai lần chạy: đúng 29 và 30 trên 40; F1 0,991 và 0,983; Recall@3 0,713 và 0,722) |
| 11 | Baseline dev, phân tích lỗi | Xong (baseline mới theo D59, D61: đúng 24/40; `multi` 3/15; Recall@3 0,713; F1 0,991; ba lần chạy trước đó đúng 23, 24, 24). Xem `docs/error-analysis.md` |
| 12 | Thí nghiệm Task 2 | Xong (thí nghiệm chính: `full_text`, `tesseract`; phụ: `cite_entries`, `rerank_full_text`). Xem `docs/experiments.md` |
| 13 | Đợt 2, khóa test | Xong: bỏ đợt 2, khóa 12 CV và 40 câu |
| 14 | Chạy test, kiểm chứng LLM chấm | Xong (test: đúng 28/40, F1 0,966, Recall@3 0,843; LLM chấm khớp 16/20 khi chấm mù, 19/20 sau khi người dùng sửa 3 điểm, D72) |
| 15 | Báo cáo | Đã viết, chờ người dùng đọc |
| 16 | Kiểm tra bản clone sạch, nộp | Đang làm: bốn lệnh trong README đã chạy được trên bản sao sạch ở máy (31/12, `eval` dùng cache). Còn: push, clone lại từ GitHub, nộp |

## Việc của người dùng

- [x] U1: key Groq trong `.env`
- [x] U2: chủ CV cv_08 và cv_16 đồng ý cho dùng CV và gửi qua API (người dùng xác nhận 30/12)
- [x] U3: đủ 24 CV. Người dùng xác nhận thông tin liên hệ trên cv_08, 16, 21 đã được thay
- [x] U4: kiểm nhãn đợt 1: 40 câu hỏi và `ie_gold.json` (30/12)
- [x] U4b: duyệt 9 câu dev mới d21 đến d29 và `job_description.md` (30/12). Sửa file này thì phải soát lại d15, d16, d26 đến d29
- [x] U4c: kiểm 20 câu test mới t21 đến t40 (người dùng báo đã kiểm, 30/12)
- [x] U5: tạo repo GitHub, đăng nhập `gh`
- [x] U6: bỏ đợt 2 (D70)
- [x] U7: chấm tay 20 câu (30/12)
- [ ] U8: gửi email nộp bài

## Đang chờ hoặc cần biết

- Chờ công ty trả lời: ngôn ngữ của bộ test, API key của ai, máy chấm có internet không.
- `eval` gọi API thật (D56), khoảng 0,4 USD mỗi lần `--fresh` cho 5 cấu hình trên dev. Số baseline của Task 11 là lần chạy `.ris/runs/baseline_final`; ba lần trước khi sửa lỗi ngôn ngữ ở `baseline_1` đến `_3`.
- `eval` đã có Recall@10 và lấy 10 đoạn (D67), nhưng `metrics.json` chưa chạy lại nên chưa có số này và chưa có `tesseract`.
- d28 trả lời đủ ý nhưng LLM chấm cho `partial`; để U7 xem.
- Chi phí API: tổng ghi trong `.ris/cost.jsonl` (sau Task 12: khoảng 3,80 USD, giới hạn phát triển là 4 USD; sau lần `eval` chính thức: 4,50 USD; `RIS_MAX_COST_USD` là 6).
- Khi thêm CV mới: chạy `uv run python -m tools.build_dataset`, rồi soát lại các câu hỏi "những ứng viên nào..." vì đáp án có thể đổi.
- Hai biến thể của `ask` đã viết sẵn cho Task 12 (D47). d30 đến d40 (trước là m02 đến m15) đã được người dùng kiểm (30/12).
- Truy xuất tạm trên 15 câu m01 đến m15 (trước khi bỏ 4 câu): Recall@3 0,267, MRR 0,467, context_recall 0,244 (`groups_full_text`: 0,967). Đã kiểm, không phải lỗi đo: truy vấn tiếng Việt do LLM viết thêm kéo về CV tiếng Việt, nên "PostgreSQL" trượt cả hai CV có đúng từ đó. Để Task 11, 12 xem xét (`hybrid`, cách gộp nhiều truy vấn).
- Lỗi trích xuất còn lại trên dev, để dành cho Task 11: đề mục nhóm kỹ năng ở cột bên bị tính là kỹ năng (cv_02, 12), IELTS ở mục ngoại ngữ bị sót (cv_12), vision tự sửa lỗi chính tả và đọc "Cảng" thành "Công" (cv_08). Đổi một chỗ xuống dòng trong prompt cũng làm F1 dao động khoảng 0,003.
