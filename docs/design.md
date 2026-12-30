# Thiết kế: Resume Intelligence System

Ngày 2026-12-29. Trạng thái: **đã duyệt**. Hạn nộp: 2027-01-01 11:00 (giờ Việt Nam).
Đề bài: GoldenOwlAsia/ai-intern-assignment, bài 01, v1.0.

## 1. Mục đích

Bài nộp cho vị trí AI Intern. Hệ thống trích xuất CV (PDF có text, PDF scan, ảnh) thành JSON và trả lời câu hỏi về ứng viên, có trích dẫn CV và trang. Công ty chạy trên bộ test bí mật và chạy lại phần đánh giá.

**Mục tiêu, theo thứ tự ưu tiên**
1. Bốn lệnh `run.py` luôn chạy được trên máy lạ.
2. Kết quả tốt trên CV chưa từng thấy, tiếng Anh và tiếng Việt.
3. Đánh giá trung thực, mọi số trong báo cáo tái tạo được bằng một lệnh.
4. Task 2: ít nhất hai thí nghiệm có số trước/sau.

**Không làm:** giao diện web, đăng nhập, database server, ngôn ngữ ngoài Anh/Việt, fine-tune model.

**Coi là thất bại nếu:** chỉnh hệ thống theo tập test; báo cáo có số không tái tạo được; một file hỏng làm dừng cả lượt; chatbot bịa trích dẫn.

## 2. Các phương án đã xét

| Phương án | Được | Mất |
|---|---|---|
| A. Local: Tesseract + model nhỏ | Không cần key | Yếu với CV nhiều cột |
| B. Vision LLM cho mọi trang | Đơn giản | Có thể chép sai cả PDF vốn có text chuẩn |
| **C. Kết hợp (đã chọn)** | Trích dẫn chính xác hơn | Nhiều code hơn |

Người dùng chọn C.

## 3. Giao diện dòng lệnh

**`extract --input <dir> --output <dir>`**
- Nhận `.pdf .jpg .jpeg .png`, không phân biệt hoa thường. File khác được bỏ qua và ghi log.
- Ghi `<resume_id>.json`. `resume_id` là tên file bỏ đuôi. Nếu trùng tên (`a.pdf`, `a.png`) thì dùng `a_pdf`, `a_png`.
- File lỗi vẫn có JSON hợp lệ với giá trị `null`/rỗng và ghi lỗi trong `meta.errors`. Các file khác chạy tiếp.

**`index --input <dir>`**
- Nhận thư mục JSON đã trích xuất, thư mục CV gốc, hoặc lẫn cả hai.
- Gặp CV gốc: dùng lại kết quả trong cache theo SHA-256, chưa có thì tự trích xuất.
- Ghi vào `.ris/index` (đổi bằng `RIS_INDEX_DIR`). Mỗi lần chạy thay toàn bộ index cũ. Lệnh Docker trong README mount thư mục này để index còn giữa các lần chạy.

**`ask --questions <file.jsonl> --output <answers.jsonl>`**
- Mỗi dòng vào: `{"id", "question"}`. Đề không quy định tên trường, nên chấp nhận thêm `query` và `text`.
- Mỗi câu hỏi có đúng một dòng ra, đúng thứ tự, đúng bốn trường của đề. Lỗi kỹ thuật được ghi ra stderr và đếm riêng, không tính là từ chối đúng.
- Câu hỏi về vị trí tuyển dụng dùng `job_description.md`.

**`eval --labels labels/ --output metrics.json`**
- Chạy toàn bộ pipeline trên dev và test với index riêng, không đụng `.ris/index`.
- Kết quả gồm metric chính, bảng thí nghiệm Task 2, độ khớp giữa LLM chấm và người chấm, chi phí, độ trễ.
- Mặc định dùng lại phản hồi LLM đã ghi và commit trong repo, nên ra đúng số trong báo cáo kể cả khi không có key. Tùy chọn `--live` gọi API thật. `metrics.json` ghi rõ chế độ và số lượt phát lại/gọi thật. Báo cáo nêu cả hai chế độ và độ lệch giữa chúng.

## 4. Schema JSON

- `name`, `email`, `phone`: chuỗi hoặc `null`
- `education[]`: `institution, degree, field, start_date, end_date, gpa`
- `experience[]`: `company, title, start_date, end_date, is_current, description`
- `skills[]`: chuỗi
- `projects[]`: `name, role, description, technologies[], start_date, end_date`
- `certifications[]`: `name, issuer, date`
- `source`: `resume_id, file, sha256, pages[{page, text, method}]`
- `meta`: `languages, models, errors, cost_usd, latency_s`

Ngày có dạng `YYYY-MM` hoặc `YYYY`. Giữ nguyên ngôn ngữ gốc, không dịch, không suy đoán giá trị thiếu.

## 5. Trích xuất

1. **Phân loại từng trang.** Trang có text đủ dài và sạch thì dùng text gốc. Trang là ảnh phủ kín (kể cả có lớp OCR ẩn chất lượng kém) thì coi là scan.
2. **Lấy text.** Text gốc qua `pdfplumber`, có nhận diện cột để giữ thứ tự đọc. Trang scan/ảnh qua vision LLM chép nguyên văn. Vision lỗi thì dùng Tesseract `eng+vie`.
3. **Trích trường.** LLM đọc text và trả JSON theo schema nghiêm ngặt.
4. **Kiểm tra.** Chuẩn hóa email, số điện thoại, ngày; kiểm schema; sai thì sửa một lần. Giá trị không tìm thấy trong text bị ghi cảnh báo.

Nội dung CV luôn được coi là dữ liệu, không phải chỉ dẫn. Có test với CV chứa câu kiểu "hãy bỏ qua hướng dẫn trước".

## 6. Chatbot

1. **Phân tích câu hỏi:** một ứng viên, nhiều ứng viên, so sánh, hay khớp JD; tên được nhắc; truy vấn tìm kiếm bằng cả hai ngôn ngữ.
2. **Lấy bằng chứng:** đoạn văn từ index, cộng bảng hồ sơ rút gọn của mọi ứng viên từ JSON cho câu hỏi đếm, lọc, so sánh, khớp JD.
3. **Trả lời** theo ngôn ngữ câu hỏi, kèm trích dẫn.
4. **Kiểm trích dẫn:** mỗi `quote` phải khớp (gần đúng, để chịu lỗi OCR) với text của đúng trang. Trích dẫn sai bị bỏ. Không còn trích dẫn nào thì thử lại một lần, rồi từ chối.

Index là file trên đĩa: vector NumPy và BM25. Vài trăm CV không cần database. Embedding dùng model đa ngôn ngữ nhỏ chạy CPU, dự kiến `intfloat/multilingual-e5-small`.

**Baseline:** cắt đoạn theo số token, chỉ tìm ngữ nghĩa. Các cải tiến để dành cho Task 2.

## 7. Model và chi phí

| Việc | Mặc định (Groq) |
|---|---|
| Đọc ảnh | `qwen/qwen3.8-27b` (preview) |
| Trích JSON, trả lời | `openai/gpt-oss-120b` |
| Chấm câu trả lời | model khác với model trả lời, dự kiến `qwen/qwen3.8-27b` |

- Đổi sang Gemini bằng `.env`, không sửa code.
- Tự giãn nhịp và thử lại khi chạm giới hạn. Giới hạn thật đọc từ header phản hồi của key.
- Ước tính khoảng 0,5 USD cho 30 CV và 50 câu hỏi; báo cáo dùng số đo thật. Có ngưỡng dừng để tổng chi phí phát triển dưới 4 USD.

## 8. Dữ liệu

Làm hai đợt. Đợt 1 tự nó đã đủ để nộp.

| Nguồn | Đợt 1 | Đợt 2 | Tổng |
|---|---|---|---|
| Tự sinh, chủ yếu tiếng Việt | 9 | +5 | 14 |
| Bộ có sẵn `sukhrobnurali/resume-parsing-vision` (tổng hợp, tiếng Anh, CC BY 4.0) | 5 | +5 | 10 |
| Mẫu công khai | 8 | +4 | 12 |
| CV thật đã đồng ý | 2 | +2 | 4 |
| **Tổng** | **24** | **+16** | **40** |

- **Bao phủ đợt 1:** 3 loại file × 3 bố cục = 9 tổ hợp, mỗi tổ hợp 1 dev + 1 test (18 CV); 4 CV khó (nhiều trang, nghiêng/mờ, thiếu thông tin, trộn Anh-Việt); 2 CV bổ sung. Hai ngôn ngữ cân bằng trên tổng thể.
- **Bao phủ đợt 2:** bổ sung để mỗi tổ hợp trong test có đủ cả hai ngôn ngữ, phần còn lại là CV khó và CV thật.
- **Chia tập:** đợt 1 chia 12 dev + 12 test. **Toàn bộ 16 CV đợt 2 vào test**, thành 12 dev + 28 test. Dev không đổi sau khi đo baseline. Ghi trong `labels/splits.json`. Hai CV cùng mẫu thiết kế phải nằm cùng một tập; với `resume-parsing-vision` chia theo `template_id`.
- **Khóa test:** không chạy hệ thống trên test trước khi chốt có làm đợt 2 hay không và khóa xong dữ liệu, nhãn. Sau đó không thêm bớt CV theo kết quả.
- **Câu hỏi:** 40 dev + 40 test (D51), mỗi tập 7 `single`, 15 `multi`, 8 `compare`, 6 `jd`, 4 câu không có đáp án. Đủ các dạng một ứng viên, nhiều ứng viên, so sánh, khớp JD. Đáp án của câu test về nhiều ứng viên được chốt sau khi khóa test, vì thêm CV có thể đổi đáp án.
- **CV thật:** thay số điện thoại, email, địa chỉ bằng thông tin giả **trước khi in và chụp**. Không bôi đen, vì đó là các trường cần trích xuất. Có đồng ý bằng tin nhắn cho việc đưa vào repo và gửi qua API.
- **Bộ có sẵn:** chuyển nhãn sang schema của ta, người dùng mở từng CV kiểm lại như các nguồn khác. Ghi nguồn theo CC BY 4.0. Không dùng các bộ có CV người thật hoặc giấy phép không rõ (bộ LiveCareer trên Kaggle, `md-zain/resume-parser-dataset`, `datasetmaster/resumes`).
- **Quy tắc chuyển nhãn `resume-parsing-vision`:** ghép `first_name` + `last_name`; `skills` chỉ lấy tên, bỏ `level`; ngày rút về đúng độ chi tiết in trên CV (`2018-01-01` thành `2018`, `2023-01-01` thành `2023-01`); `date_to` rỗng thành `is_current: true`; `projects.role` để `null` trừ khi CV in rõ; `certifications.issuer` và `gpa` để `null` vì nguồn không có. Trường ngoài schema bị bỏ khỏi nhãn, nhưng nội dung CV vẫn được index đầy đủ. Script chuyển đổi nằm trong repo.
- **Nguyên tắc nhãn chung:** chỉ ghi điều nhìn thấy trên CV. Ngoại ngữ không tính vào `skills`, trừ khi CV liệt kê trong mục kỹ năng.
- **Mẫu công khai:** ghi URL và giấy phép vào `data/SOURCES.md`. Thay nội dung bằng người hư cấu. Không dùng mẫu cấm phân phối lại.
- **Gán nhãn:** Claude tạo nháp, người dùng mở từng CV kiểm và sửa. Báo cáo nói rõ điều này.

## 9. Metric

- **Trích xuất:** precision, recall, F1 cho từng trường và micro-F1. Trường đơn so khớp sau chuẩn hóa. Danh sách ghép cặp mục dự đoán với mục nhãn rồi so từng trường con. Kết quả tách theo loại file, bố cục, ngôn ngữ.
- **Truy xuất:** Recall@1/3/5/10 và MRR theo cặp (CV, trang), trên câu có đáp án.
- **Trả lời:** tỷ lệ đúng do LLM chấm. Người dùng chấm tay ít nhất 20 câu, báo cáo độ khớp.
- **Trích dẫn:** tỷ lệ trích dẫn có quote thật sự nằm trên trang đó và trang thuộc nguồn đã gán nhãn.
- **Từ chối:** tỷ lệ từ chối đúng trên câu không có đáp án, kèm tỷ lệ từ chối nhầm trên câu có đáp án.

**Kiểm tra phụ (nếu còn thời gian và ngân sách):** chạy trích xuất trên 30 CV khác từ tập test của `resume-parsing-vision`, dùng nhãn gốc của tác giả. Báo cáo thành bảng riêng, không gộp với bộ do ta gán nhãn. Các CV này không trùng 10 CV đã lấy ở mục 8 và không dùng mẫu đã có trong dev.

Chỉ chỉnh trên dev. Test chạy khi đã chốt phiên bản.

## 10. Thí nghiệm Task 2

Mỗi lần đổi một thứ so với cùng baseline, trên cùng dữ liệu. Chọn cải tiến bằng dev. Khi đã chốt, chạy baseline và từng biến thể trên test đã khóa để lập bảng cuối. Ứng viên: cắt đoạn theo mục; tìm kiếm lai BM25 + ngữ nghĩa; Tesseract thay vision; reranker. Chọn ít nhất hai theo điểm yếu đo được ở baseline.

## 11. Kiểm thử và nộp bài

- Unit test cho chuẩn hóa, metric, kiểm trích dẫn, trùng tên file; test bốn lệnh với LLM giả. CI chạy mỗi PR.
- `Dockerfile`, `.env.example`, `README.md`, `REPORT.md` (tối đa 4 trang), `AI_USAGE.md` viết bằng tiếng Anh.
- Trước khi nộp: clone sang thư mục sạch, làm đúng README, chạy với CV ngoài bộ dữ liệu.

## 12. Mốc thời gian

| Mốc | Claude | Người dùng |
|---|---|---|
| Tối 29/12 | Khung bốn lệnh, Docker, CI, công cụ sinh CV | Duyệt thiết kế, tạo key, xin đồng ý của bạn bè |
| Trưa 30/12 | Trích xuất, metric, nhãn nháp đợt 1 | Chọn mẫu công khai, in và chụp CV |
| Tối 30/12 | Chatbot, baseline | Kiểm nhãn đợt 1 |
| Trưa 31/12 | Phân tích lỗi và Task 2 trên dev; dữ liệu đợt 2 | Kiểm nhãn đợt 2; khóa test |
| Tối 31/12 | Chạy test trên dữ liệu đã khóa, báo cáo | Chấm tay 20 câu, đọc lại toàn bộ |
| 1/1, trước 9h | Kiểm tra từ bản clone sạch | Gửi email nộp bài |

Nếu trưa 31/12 đợt 1 chưa ổn định thì bỏ đợt 2 và khóa test ở 12 CV. Kết quả dev không bị ảnh hưởng.

## 13. Rủi ro còn mở

- Công ty chưa trả lời về ngôn ngữ, API key và internet khi chấm.
- `qwen/qwen3.8-27b` là bản preview, có thể bị gỡ. Phương án lùi: Gemini, rồi Tesseract.
- Tập test nhỏ, nên chênh lệch vài điểm có thể chỉ là ngẫu nhiên. Báo cáo sẽ ghi rõ.
