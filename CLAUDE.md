# Resume Intelligence System

Bài nộp AI Intern cho Golden Owl ([đề bài v1.0](https://github.com/GoldenOwlAsia/ai-intern-assignment/tree/main/assignments/01-resume-intelligence)). Trích xuất CV (PDF text, PDF scan, ảnh; Anh và Việt) thành JSON và trả lời câu hỏi có trích dẫn CV, trang. Công ty chấm trên bộ test bí mật.

**Hạn nộp: 11:00 ngày 1/1/2027 (giờ Việt Nam).** Mục tiêu nội bộ: xong tối 31/12.

## Trạng thái hiện tại

@.claude/progress.md

## Đọc ở đâu

| Cần biết | File |
|---|---|
| Hệ thống phải làm gì, vì sao | `docs/design.md` (đã duyệt) |
| Từng task: file, giao diện, test, điều kiện xong | `docs/plan.md` (chỉ đọc task đang làm) |
| Các quyết định đã chốt và lý do | `.claude/decisions.md` |
| Quy tắc dữ liệu, nhãn, đánh giá | `.claude/rules/` |

## Lệnh

```bash
uv sync                                                  # cài môi trường
uv run pytest -q                                         # test
uv run ruff check . && uv run ruff format --check .      # lint
uv run python -m ris.schema                              # sinh lại resume.schema.json
uv export -q --no-dev --no-hashes -o requirements.txt    # sau khi đổi dependency
docker build -t resume-intelligence .
```

## Quy tắc bắt buộc

- **Không đổi giao diện** bốn lệnh `extract`, `index`, `ask`, `eval` và bốn trường của dòng trả lời. Lệnh không chạy là bài bị dừng chấm.
- **Không bịa số.** Mọi số trong báo cáo phải do `run.py eval` tạo ra.
- **Không chỉnh hệ thống theo tập test.** Không chạy test trước khi `test_locked` là `true`.
- **Không commit** `.env`, `.ris/`, hay số điện thoại, email, địa chỉ của người thật.
- Chi phí API: phát triển dưới 4 USD, 30 CV dưới 2 USD.

## Cách làm việc

1. Làm **từng task một**, mỗi task một nhánh `task-NN-ten`. Viết test trước, xem nó fail, rồi mới viết code.
2. Hết task: chạy test và lint, cập nhật `.claude/progress.md`, commit, báo kết quả rồi **dừng chờ người dùng duyệt**. Được duyệt thì gộp ở `main` local bằng `git merge --ff-only`, push `main`, rồi xem CI. Không push nhánh con, không tạo merge commit.
3. Quyết định mới hoặc làm khác kế hoạch: ghi vào `.claude/decisions.md`.
4. AI làm sai: ghi ngay vào `AI_USAGE.md` (sai gì, phát hiện bằng cách nào).
5. Trao đổi với người dùng bằng tiếng Việt. Code, comment và tài liệu nộp bài bằng tiếng Anh.
