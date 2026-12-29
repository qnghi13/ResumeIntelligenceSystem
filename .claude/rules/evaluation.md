---
paths:
  - "ris/evaluation/**"
  - "eval/**"
  - "metrics.json"
  - "REPORT.md"
---

# Đánh giá

- Chỉ chỉnh prompt, tham số, code theo **dev**. Sau khi chạy test, không đổi gì theo kết quả test.
- `BASELINE` đóng băng từ tag `baseline`. Mỗi biến thể chỉ đổi **một** thứ so với baseline.
- Giữ cả thí nghiệm không hiệu quả trong báo cáo.
- Câu lỗi kỹ thuật tính là sai, không tính là từ chối đúng.
- Sửa nhãn sau khi đo chỉ khi nhãn sai so với CV; ghi vào `.claude/decisions.md` và chạy lại mọi biến thể.
- Công thức chấm: Task 4 và Task 7 trong `docs/plan.md`.
- Tập test nhỏ: nêu số lượng mẫu cạnh mỗi tỷ lệ, không kết luận từ chênh lệch vài điểm.
