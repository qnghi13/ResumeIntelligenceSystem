---
paths:
  - "data/**"
  - "labels/**"
  - "tools/**"
---

# Dữ liệu và nhãn

- Nhãn chỉ ghi điều **nhìn thấy trên CV**. Không suy đoán, không dịch. Thiếu thì `null` hoặc `[]`.
- Ngày ghi đúng độ chi tiết in trên CV: `YYYY-MM` hoặc `YYYY`.
- Ngoại ngữ không tính vào `skills`, trừ khi CV liệt kê trong mục kỹ năng.
- Claude chỉ tạo nhãn nháp. Người dùng kiểm từng CV; phần sửa của họ được commit riêng.
- Hai CV cùng mẫu thiết kế phải nằm cùng một tập. Từ `resume-parsing-vision`: dev chỉ dùng `classic`; test chỉ dùng `sidebar`, `two_column`.
- 10 CV của bộ đó lấy từ tập `validation`; 30 CV kiểm tra phụ lấy từ tập `test`.
- Mọi CV bên ngoài phải có link và giấy phép trong `data/SOURCES.md`.
- CV thật: thay số điện thoại, email, địa chỉ **trước khi in và chụp**; cần có đồng ý của chủ CV.
- Bảng phân bổ 24 CV đợt 1: Task 3 trong `docs/plan.md`.
