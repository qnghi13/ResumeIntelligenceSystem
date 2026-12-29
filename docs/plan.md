# Resume Intelligence System: kế hoạch triển khai

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bốn lệnh `run.py` trích xuất CV thành JSON, trả lời câu hỏi có trích dẫn, và tái tạo mọi số trong báo cáo.

**Architecture:** Mỗi trang CV được đổi thành text (text gốc, vision LLM hoặc Tesseract), sau đó LLM trích JSON theo schema. Chatbot kết hợp tìm kiếm trên đoạn văn với bảng hồ sơ lấy từ JSON, rồi code kiểm từng trích dẫn. `eval` chạy các cấu hình có tên trên dev/test bằng phản hồi LLM đã ghi.

**Tech Stack:** Python 3.12, uv, pydantic, pdfplumber, pypdfium2, Pillow, pytesseract, openai SDK (endpoint tương thích của Groq/Gemini), onnxruntime + tokenizers, rank-bm25, rapidfuzz, scipy, pytest, Docker, GitHub Actions. Chỉ dùng khi tạo dữ liệu: Playwright Chromium, Jinja2.

**Spec:** [design.md](design.md)

## Cách làm việc

- Làm **từng task một**. Hết mỗi task, Claude dừng, báo kết quả kiểm chứng và chờ người dùng đồng ý mới sang task sau.
- Mỗi task một nhánh `task-NN-ten`, commit nhỏ, gộp vào `main` local bằng `git merge --ff-only` sau khi được duyệt, rồi push `main` và xem CI. Không push nhánh con.
- Mỗi lần AI làm sai được ghi ngay vào `AI_USAGE.md`: sai gì, phát hiện bằng cách nào.

## Global Constraints

- Lệnh đúng nguyên văn: `extract --input <dir> --output <dir>`, `index --input <dir>`, `ask --questions <file.jsonl> --output <answers.jsonl>`, `eval --labels labels/ --output metrics.json`.
- Dòng trả lời có đúng bốn trường: `id`, `answer`, `citations: [{resume_id, page, quote}]`, `answerable`.
- Tám trường gốc bắt buộc: `name, email, phone, education, experience, skills, projects, certifications`. Thiếu thì `null` hoặc `[]`.
- Secret chỉ nằm trong `.env`. `.env`, `.ris/` không bao giờ được commit.
- 30 CV trên máy chấm dưới 2 USD. Tổng chi phí phát triển dưới 4 USD.
- Chỉ chỉnh hệ thống theo dev. `eval` từ chối chạy test khi `labels/splits.json` chưa có `"test_locked": true`.
- `REPORT.md` tối đa 4 trang. Tài liệu nộp bài viết bằng tiếng Anh.
- CV thật: số điện thoại, email, địa chỉ phải là thông tin giả trước khi vào repo, vì lịch sử Git không xóa sạch được.

## Review Focus

1. Ảnh điện thoại có cờ xoay EXIF: phải được xoay thẳng trước khi đọc (Task 5).
2. Câu hỏi gõ tên không dấu ("Nguyen Van An"): phải tìm ra "Nguyễn Văn An" (Task 9).
3. Tiếng Việt dạng Unicode tổ hợp (NFD) trong PDF hoặc tên file: phải so khớp như dạng NFC (Task 4, 5).
4. File câu hỏi có BOM, dòng trống hoặc một dòng JSON hỏng: các câu còn lại vẫn được trả lời (Task 9).
5. Chạy `ask` khi chưa `index`: báo lỗi dễ hiểu, exit code khác 0, không in traceback (Task 9).

## Việc nào chạy song song được?

```text
Task 1 ─┬─ Task 2 ──────────────┐
        ├─ Task 3 (dữ liệu) ─ U4 kiểm nhãn ───────────┐
        ├─ Task 4 (metric IE) ──┼─ Task 6 ─ Task 8 ─ Task 9 ─ Task 10 ─ Task 11 ─ Task 12 ─ Task 14 ─ Task 15 ─ Task 16
        ├─ Task 5* (đọc trang) ─┘                             │                      │
        └─ Task 7 (metric QA) ────────────────────────────────┘       Task 13 (đợt 2, khóa test)
```
`*` Task 5 cần giao diện `LLMClient` của Task 2, nhưng viết và test được với LLM giả.

| Nhóm | Làm cùng lúc | Vì sao không đụng nhau |
|---|---|---|
| **A** | Task 2, 3, 4, 5, 7 (sau Task 1) | Mỗi task một nhóm file riêng |
| **B** | Người dùng kiểm nhãn (U4) trong khi Claude làm Task 6, 8, 9 | Code không phụ thuộc nhãn |
| **C** | Task 13 trong khi làm Task 12 | Task 12 chỉ dùng dev; Task 13 chỉ thêm vào test |
| **D** | Khung `README.md` từ Task 1; `AI_USAGE.md` ghi suốt dự án | Chỉ là tài liệu |

**Không được song song:** Task 11 phải chờ nhãn dev đã kiểm (U4). Task 14 phải chờ khóa test (Task 13) và chốt cấu hình (Task 12).

### Việc của người dùng

| Mã | Việc | Cần xong trước | Song song với |
|---|---|---|---|
| U1 | Tạo key Groq, tự điền vào `.env` | Task 2, bước gọi thử | Task 1 |
| U2 | Xin đồng ý của bạn bè: CV vào repo, được gửi qua API; hỏi rõ có đồng ý repo **công khai** không | U3 | Task 1 |
| U3 | Chọn 8 mẫu công khai (link + giấy phép), thay nội dung hư cấu; sửa 2 CV thật; in và chụp các CV đánh dấu 📷 | Hoàn tất Task 3 | Task 2, 4, 5, 7 |
| U4 | Kiểm nhãn trích xuất và câu hỏi đợt 1, **dev trước, test sau** | Dev: Task 11. Test: Task 13 | Task 6, 8, 9 |
| U5 | Tạo repo GitHub, đăng nhập `gh` | Lần push đầu tiên | Bất cứ lúc nào |
| U6 | Chuẩn bị 4 mẫu công khai và 2 CV thật đợt 2, kiểm nhãn | Task 13 | Task 11, 12 |
| U7 | Chấm tay 20 câu trả lời, không xem điểm của LLM trước | Task 14, bước cuối | Task 15 |
| U8 | Đọc báo cáo, gửi email nộp bài | 1/1/2027, trước 9h | – |

## Cấu trúc file

| File | Trách nhiệm |
|---|---|
| `run.py` | Đọc tham số, gọi `ris`, trả exit code |
| `ris/config.py` | `Settings` từ `.env`; `PipelineConfig`, `BASELINE`, `FINAL` |
| `ris/schema.py`, `resume.schema.json` | Model pydantic và JSON Schema sinh từ đó |
| `ris/llm.py` | Gọi LLM, thử lại, cache, ghi/phát lại, tính tiền |
| `ris/prompts.py` | Mọi prompt |
| `ris/normalize.py` | Unicode, ngày, số điện thoại, email, bỏ dấu |
| `ris/grounding.py` | Tìm quote trong các trang |
| `ris/ingest.py` | Liệt kê file, phân loại trang, lấy text |
| `ris/extract.py` | Text thành `Resume` |
| `ris/chunking.py`, `ris/embed.py`, `ris/index.py` | Cắt đoạn, embedding, lưu và tìm |
| `ris/answer.py` | Phân tích câu hỏi, trả lời, kiểm trích dẫn |
| `ris/evaluation/{ie,retrieval,qa,runner}.py` | Metric và lệnh `eval` |
| `tools/` | `make_resumes.py`, `import_rpv.py`, `degrade.py`, `check_labels.py` |
| `data/resumes/{dev,test}/`, `data/SOURCES.md` | CV và nguồn |
| `labels/` | `ie_gold.json`, `qa_gold.jsonl`, `splits.json`, `judge_human.jsonl`, `GUIDE.md` |
| `eval/recorded/` | Phản hồi LLM và embedding đã ghi |

---

### Task 1: Khung chạy được từ đầu đến cuối

**Files:** Create `run.py`, `ris/config.py`, `ris/schema.py`, `resume.schema.json`, `pyproject.toml`, `uv.lock`, `requirements.txt`, `Dockerfile`, `.dockerignore`, `.gitignore`, `.env.example`, `.github/workflows/ci.yml`, `README.md`, `AI_USAGE.md`, `job_description.md`, `tests/test_cli.py`, `tests/test_schema.py`

**Interfaces — Produces:**
- `Resume`, `Education`, `Experience`, `Project`, `Certification`, `Source`, `PageText(page: int, text: str, method: str)`, `Meta` với đúng các trường ở mục 4 của spec
- `Resume.empty(source: Source, error: str) -> Resume`
- `PipelineConfig(chunking="tokens", retrieval="dense", vision="llm", rerank=False, top_k=5)`; `BASELINE`, `FINAL` (ban đầu bằng nhau). `run.py` dùng `FINAL`.
- `Settings.load() -> Settings`; `main(argv: list[str]) -> int`

- [x] **Bước 1:** `git init`, viết `.gitignore` (gồm `.env`, `.ris/`) và commit cùng `docs/` trước mọi thứ khác.
- [x] **Bước 2:** Viết test, chạy `uv run pytest`, thấy FAIL:
  - `test_extract_writes_one_valid_json_per_resume`: 2 file vào, 2 JSON ra, đều hợp lệ theo `resume.schema.json`
  - `test_ask_outputs_exact_contract_keys`: `set(line) == {"id", "answer", "citations", "answerable"}`
  - `test_schema_file_matches_models`: file schema trong repo bằng schema sinh từ model
  - `test_missing_input_dir_returns_exit_code_2`
- [x] **Bước 3:** Viết bốn lệnh trả kết quả giả hợp lệ. Chạy test, thấy PASS.
- [x] **Bước 4:** Viết `Dockerfile` (`python:3.12-slim`, `tesseract-ocr`, `tesseract-ocr-vie`, `ENTRYPOINT ["python", "run.py"]`) và CI chạy lint, test, build image.
- [x] **Bước 5:** Kiểm chứng: bốn lệnh chạy được bằng `python run.py` và bằng `docker run`, index còn giữa hai container khi mount `.ris`. Commit.

**Xong khi:** clone sạch chạy được cả bốn lệnh theo đúng README.

### Task 2: Lớp gọi LLM (nhóm A)

**Files:** Create `ris/llm.py`, `tools/probe_limits.py`, `tests/test_llm.py`

**Interfaces — Produces:**
- `LLMClient(settings, mode: Literal["live", "cache", "replay"], record_dir: Path | None = None)`
- `.complete(role: Literal["vision", "text", "judge"], system: str, user: str, images: list[ImageInput] = [], schema: dict | None = None) -> LLMResult`
- `ImageInput(data: bytes, cache_id: str)`; `LLMResult(text, data, cost_usd, latency_s, replayed)`; lỗi `LLMUnavailable`, `BudgetExceeded`
- `FakeLLM(responses)` trong `tests/fakes.py` cho các task khác

**Quyết định:** khóa cache là SHA-256 của model + prompt + schema + `cache_id`. `cache_id` là SHA-256 của file CV + số trang, không phải pixel, vì ảnh render có thể khác giữa các máy. `RIS_MAX_COST_USD` trống nghĩa là không giới hạn, để không chặn máy chấm; `.env` của ta đặt 4.

- [x] **Bước 1:** Test, thấy FAIL: `test_retries_after_429_using_retry_after`, `test_same_request_hits_cache_once`, `test_replay_miss_without_key_raises_LLMUnavailable`, `test_replay_returns_recorded_cost_and_latency`, `test_budget_stops_before_call`, `test_invalid_json_is_retried_once`, `test_api_key_never_in_recorded_files`.
- [x] **Bước 2:** Đọc tài liệu Groq và Gemini về endpoint tương thích OpenAI, JSON Schema nghiêm ngặt và mức suy luận của `gpt-oss`. Viết `ris/llm.py`. Chạy test, thấy PASS.
- [x] **Bước 3 (cần U1):** `python tools/probe_limits.py` gọi mỗi model một lần, in giới hạn thật từ header, chi phí, kết quả JSON Schema và một ảnh chữ tiếng Việt. Ghi kết quả vào README. Commit.

**Điểm quyết định:** nếu giới hạn thật dưới khoảng 200 lượt/ngày, hoặc model đọc ảnh chép sai dấu tiếng Việt nhiều, dừng lại và chọn lại nhà cung cấp trước Task 6.

### Task 3: Dữ liệu đợt 1 và nhãn nháp (nhóm A)

**Files:** Create `tools/make_resumes.py`, `tools/import_rpv.py`, `tools/degrade.py`, `tools/check_labels.py`, `tools/templates/`, `data/`, `labels/`, `tests/test_data_tools.py`

**Interfaces — Produces:**
- `ie_gold.json`: `{resume_id: {8 trường}}`, theo model của Task 1
- `qa_gold.jsonl`: `{"id", "split", "type": "single|multi|compare|jd|unanswerable", "question", "expected_answer", "answerable", "sources": [{"resume_id", "page"}]}`
- `splits.json`: `{"test_locked": false, "resumes": {resume_id: {"split", "wave", "type", "layout", "language", "source", "template"}}}`

**Bảng phân bổ đợt 1.** G = tự sinh, R = resume-parsing-vision, P = mẫu công khai, C = CV thật, 📷 = in và chụp thật.

| Ô | Dev | Test |
|---|---|---|
| PDF text, một cột | P, Anh | G, Việt |
| PDF text, nhiều cột | G, Việt | P, Anh |
| PDF text, thiết kế | P, Việt | P, Anh |
| PDF scan, một cột | R `classic`, Anh | C, Việt 📷 |
| PDF scan, nhiều cột | G, Việt | R `sidebar`, Anh |
| PDF scan, thiết kế | P, Anh 📷 | G, Việt |
| Ảnh, một cột | R `classic`, Anh | G, Việt |
| Ảnh, nhiều cột | C, Việt 📷 | R `two_column`, Anh |
| Ảnh, thiết kế | G, Việt | P, Việt 📷 |
| Khó 1 | G, Anh, 3 trang trở lên | G, Việt, thiếu thông tin |
| Khó 2 | P, Việt, nghiêng và mờ 📷 | P, trộn Anh-Việt |
| Bổ sung | G, Anh, PDF text | R `sidebar`, Anh, ảnh |

Tổng: 12 dev + 12 test; G 9, R 5, P 8, C 2. Nếu CV thật có bố cục khác bảng thì đổi chỗ với một CV cùng tập. CV từ R lấy ở tập `validation` của bộ gốc, để 30 CV kiểm tra phụ lấy từ tập `test` không trùng.

- [x] **Bước 1:** Test, thấy FAIL: `test_rpv_year_only_dates_are_trimmed` (`2018-01-01` với CV in `2018 - 2022` thành `2018`), `test_rpv_month_dates_are_trimmed` (thành `2023-01`), `test_rpv_open_end_sets_is_current`, `test_rpv_role_is_null_when_not_printed`, `test_no_template_in_both_splits`, `test_every_label_matches_schema`.
- [x] **Bước 2:** Viết bốn công cụ. `make_resumes.py` dùng ít nhất 5 mẫu HTML khác nhau, seed cố định, và xuất nhãn từ cùng dữ liệu nguồn. `check_labels.py` báo mọi giá trị nhãn không tìm thấy trên CV. Test PASS.
- [x] **Bước 3:** Tạo 9 CV G, 5 CV R. Mở từng file xem font, dấu tiếng Việt, tràn trang.
- [ ] **Bước 4 (cần U3):** Đưa 10 CV của P và C vào, ghi `data/SOURCES.md`, tạo nhãn nháp.
- [x] **Bước 5:** Viết `labels/GUIDE.md` (quy tắc nhãn ở mục 8 của spec; "không ứng viên nào có X" được tính là không có đáp án). Soạn nháp 20 câu dev và 20 câu test, mỗi tập 4 câu không có đáp án.
- [x] **Bước 6:** Chạy `check_labels.py`, commit, bàn giao cho U4. Sửa của người dùng được commit riêng để thấy rõ phần kiểm tay.

### Task 4: Chuẩn hóa và metric trích xuất (nhóm A)

**Files:** Create `ris/normalize.py`, `ris/evaluation/ie.py`, `tests/test_normalize.py`, `tests/test_ie_metrics.py`

**Interfaces — Produces:**
- `nfc(s)`, `fold(s)` (bỏ dấu, chữ thường, `đ` thành `d`), `normalize_phone(s) -> str | None`, `normalize_email(s) -> str | None`, `normalize_date(s) -> str | None`, `is_present_word(s) -> bool`
- `score_ie(gold: dict[str, dict], pred: dict[str, dict]) -> dict` trả `tp, fp, fn, precision, recall, f1` cho từng trường và micro

**Quy tắc chấm:** trường đơn so bằng nhau sau chuẩn hóa, giữ dấu ở tên. Mục trong danh sách ghép cặp bằng Hungarian theo trường khóa (`institution+degree`, `company+title`, `name`), ngưỡng `token_sort_ratio >= 80`. Trường con khớp khi `ratio >= 90`; ngày phải bằng nhau; `description` dùng `token_set_ratio >= 80`. Kỹ năng khớp khi `ratio >= 90` sau `fold`. Cả hai cùng rỗng thì không tính.

- [ ] **Bước 1:** Test chuẩn hóa, thấy FAIL:

```python
@pytest.mark.parametrize(
    "raw,want",
    [
        ("Tháng 3/2021", "2021-03"),
        ("03/2021", "2021-03"),
        ("Mar 2021", "2021-03"),
        ("2021", "2021"),
        ("15/03/2021", "2021-03"),
        ("Hiện tại", None),
        ("", None),
    ],
)
def test_normalize_date(raw, want):
    assert normalize_date(raw) == want


def test_phone_vn_prefix():
    assert normalize_phone("+84 912 345 678") == normalize_phone("0912.345.678")


def test_nfd_equals_nfc():
    assert nfc("Nguye\u0302\u0303n") == "Nguyễn"


def test_fold():
    assert fold("Đặng Văn Ấn") == "dang van an"
```

- [ ] **Bước 2:** Test metric, thấy FAIL: dự đoán trùng nhãn cho F1 = 1.0; thiếu 1 trong 4 kỹ năng cho recall 0.75, precision 1.0; thừa 1 cho precision 0.8 khi có 4 đúng; đảo thứ tự kinh nghiệm không đổi điểm; bịa email khi nhãn `null` tăng `fp`; thiếu cả CV thì mọi trường nhãn thành `fn`.
- [ ] **Bước 3:** Viết code, test PASS, commit.

### Task 5: Đọc trang (nhóm A)

**Files:** Create `ris/ingest.py`, `ris/grounding.py`, `ris/prompts.py`, `tests/test_ingest.py`, `tests/test_grounding.py`

**Interfaces — Produces:**
- `discover(input_dir: Path) -> list[SourceFile]`, đệ quy, sắp xếp ổn định; `SourceFile(resume_id, path, sha256, kind)`
- `read_pages(src: SourceFile, llm: LLMClient, cfg: PipelineConfig) -> list[PageText]`; `method` là `native`, `vision` hoặc `tesseract`
- `find_quote(quote: str, pages: list[PageText], threshold: int = 90) -> QuoteMatch | None`; `QuoteMatch(page, score)`

**Quy tắc:** trang dùng text gốc khi có ít nhất 50 ký tự khác khoảng trắng, ít nhất 90% ký tự in được, và không có ảnh phủ từ 80% trang. Còn lại render 200 dpi, mỗi trang một lượt vision.

- [ ] **Bước 1:** Test, thấy FAIL: `test_same_stem_gets_extension_suffix` (`a_pdf`, `a_png`), `test_uppercase_extension_accepted`, `test_two_columns_read_in_order` (hết cột trái mới sang cột phải), `test_scan_with_hidden_ocr_layer_uses_vision`, `test_exif_rotated_photo_is_uprighted`, `test_vision_failure_falls_back_to_tesseract`, `test_nfd_text_and_filename_become_nfc`, `test_find_quote_tolerates_ocr_noise_but_not_other_number` (chấp nhận sai một chữ cái; từ chối khi quote ghi `2021` mà trang ghi `2019`).
- [ ] **Bước 2:** Viết code. `find_quote` yêu cầu mọi chữ số trong quote phải khớp chính xác. Test PASS.
- [ ] **Bước 3:** Chạy trên CV dev đã có, xem bằng mắt thứ tự đọc ở CV nhiều cột. Commit.

### Task 6: Trích xuất và lệnh `extract`

**Files:** Create `ris/extract.py`, `tests/test_extract.py`; Modify `run.py`, `ris/prompts.py`
**Consumes:** Task 2, 4, 5. **Produces:** `extract_resume(src, llm, cfg) -> Resume`, `extract_dir(input_dir, output_dir, llm, cfg) -> ExtractSummary(ok, failed, cost_usd)`

- [ ] **Bước 1:** Test với `FakeLLM`, thấy FAIL: `test_corrupt_and_encrypted_pdf_give_valid_empty_record`, `test_other_files_continue_after_failure`, `test_schema_error_repaired_once`, `test_value_not_in_text_is_warned`, `test_prompt_injection_is_treated_as_data`, `test_output_contains_page_text`.
- [ ] **Bước 2:** Viết code, chạy 4 CV song song (`RIS_CONCURRENCY`, mặc định 4). Exit code 1 chỉ khi mọi file đều lỗi. Test PASS.
- [ ] **Bước 3:** Chạy thật trên 12 CV dev. Báo F1 tạm (nếu dev đã kiểm nhãn), chi phí và thời gian mỗi CV. Commit.

### Task 7: Metric truy xuất và hỏi đáp (nhóm A)

**Files:** Create `ris/evaluation/retrieval.py`, `ris/evaluation/qa.py`, `tests/test_retrieval_metrics.py`, `tests/test_qa_metrics.py`

**Interfaces — Produces:**
- `recall_at_k(ranked: list[tuple[str, int]], relevant: set[tuple[str, int]], k: int) -> float`; `mrr(...) -> float`
- `citation_accuracy(answers, gold, pages) -> float`, `refusal_rates(answers, gold) -> dict` với `correct_refusal`, `false_refusal`
- `judge_answer(question, expected, actual, llm) -> Literal["correct", "partial", "incorrect"]`; `judge_agreement(judge, human) -> dict` với `agreement`, `kappa`, `n`

**Quy tắc:** thứ hạng là các cặp (CV, trang) không lặp, theo đoạn điểm cao nhất. Tỷ lệ đúng chỉ tính `correct`; `partial` báo riêng. Câu lỗi kỹ thuật tính là sai và không được tính là từ chối đúng.

- [ ] **Bước 1:** Test tính tay, thấy FAIL: 1 trong 2 trang đúng nằm trong top 3 cho Recall@3 = 0.5; trang đúng đầu tiên ở hạng 2 cho MRR = 0.5; quote có thật nhưng sai CV tính là trích dẫn sai; 3 trong 4 câu từ chối đúng cho 0.75.
- [ ] **Bước 2:** Viết code, test PASS, commit.

### Task 8: Lệnh `index`

**Files:** Create `ris/chunking.py`, `ris/embed.py`, `ris/index.py`, `tests/test_index.py`; Modify `run.py`, `Dockerfile`
**Consumes:** `Resume` (Task 1), `extract_resume` (Task 6)

**Interfaces — Produces:**
- `Chunk(chunk_id, resume_id, page, section, text)`; `chunk_resume(r: Resume, cfg) -> list[Chunk]`
- `Embedder.encode(texts: list[str], kind: Literal["query", "passage"]) -> np.ndarray`
- `build_index(input_dir, index_dir, llm, cfg) -> int`; `load_index(index_dir) -> Index`, lỗi `IndexMissing`
- `Index.resumes: dict[str, Resume]`; `Index.search(queries: list[str], k: int, resume_ids: set[str] | None = None) -> list[Hit(chunk, score)]`

**Quy tắc baseline:** 200 token, chồng 40, không vượt ranh giới trang; mỗi đoạn mang tên ứng viên ở đầu.

- [ ] **Bước 1:** Test, thấy FAIL: `test_index_from_json_dir_without_originals`, `test_index_from_raw_dir_reuses_cache`, `test_mixed_dir_has_no_duplicates`, `test_reindex_replaces_old_candidates`, `test_failed_build_keeps_old_index`, `test_chunk_never_crosses_page`.
- [ ] **Bước 2:** Kiểm tra `intfloat/multilingual-e5-small` có file ONNX. Có thì dùng onnxruntime, không thì dùng sentence-transformers bản CPU. Đóng gói model vào Docker image, vì máy chấm có thể không có internet.
- [ ] **Bước 3:** Viết code, ghi vào thư mục tạm rồi đổi tên. Test PASS. Thử câu tiếng Việt tìm ra CV tiếng Anh. Commit.

### Task 9: Lệnh `ask`

**Files:** Create `ris/answer.py`, `tests/test_answer.py`; Modify `run.py`, `ris/prompts.py`
**Consumes:** Task 2, 5 (`find_quote`), 8

**Interfaces — Produces:**
- `QuestionPlan(kind: "single" | "multi" | "compare" | "jd", resume_ids: list[str], queries: list[str])`
- `retrieve(question, plan, index, cfg) -> list[Hit]` (metric truy xuất đo đúng hàm này)
- `answer_question(qid, question, index, llm, cfg, jd: str | None) -> AnswerTrace(answer, plan, hits, error, cost_usd, latency_s)`

**Quyết định:** LLM trả `resume_id` và `quote`; **code** xác định `page` bằng `find_quote`. Các đoạn đưa vào prompt được sắp theo CV và trang, không theo điểm, để phát lại ổn định. Bảng hồ sơ rút gọn của mọi ứng viên dùng cho `multi`, `compare`, `jd`.

- [ ] **Bước 1:** Test, thấy FAIL: `test_unaccented_name_finds_candidate`, `test_bom_blank_and_broken_lines_do_not_stop_run`, `test_ask_without_index_exits_2_with_message`, `test_fake_quote_is_dropped`, `test_no_valid_citation_retries_once_then_refuses`, `test_quote_page_is_corrected`, `test_count_question_sees_all_candidates` (20 CV, `top_k=5`, vẫn đếm đủ), `test_llm_error_still_writes_line`, `test_accepts_query_and_text_keys`, `test_missing_jd_does_not_crash`.
- [ ] **Bước 2:** Viết code, test PASS.
- [ ] **Bước 3:** Chạy 20 câu dev, đọc từng câu trả lời và trích dẫn. Commit.

### Task 10: Lệnh `eval`

**Files:** Create `ris/evaluation/runner.py`, `eval/recorded/`, `tests/test_eval.py`; Modify `run.py`, `.github/workflows/ci.yml`
**Consumes:** Task 4, 7, 9

**Interfaces — Produces:** `VARIANTS: dict[str, PipelineConfig]`, luôn có `"baseline": BASELINE`; `run_eval(labels_dir, output, live: bool) -> dict`. `metrics.json` có `mode, replayed_calls, live_calls, replay_misses, test_locked, splits.{dev,test}.{variant}.{ie,retrieval,qa,cost,latency}, judge_validation`.

**Quyết định:** embedding của corpus đánh giá cũng được ghi lại, vì sai số dấu phẩy động giữa các máy có thể đổi thứ hạng và làm hụt bản ghi. Khi `replay_misses > 0`, in cảnh báo rõ; không có key thì exit code 1.

- [ ] **Bước 1:** Test, thấy FAIL: `test_test_split_refused_when_unlocked`, `test_eval_does_not_touch_user_index`, `test_replay_twice_gives_identical_metrics`, `test_replay_works_without_key_or_network`, `test_ie_breakdown_by_type_layout_language`.
- [ ] **Bước 2:** Viết code, test PASS. Thêm vào CI: chạy `eval` ở chế độ phát lại, so với `metrics.json` trong repo.
- [ ] **Bước 3:** Commit.

### Task 11: Baseline trên dev và phân tích lỗi

**Cần:** nhãn dev đã qua U4. **Files:** Create `docs/error-analysis.md`; Modify `eval/recorded/`, `metrics.json`

- [ ] **Bước 1:** Sửa lỗi lập trình rõ ràng, rồi gắn tag `baseline`. Từ đây `BASELINE` không đổi.
- [ ] **Bước 2:** `python run.py eval --labels labels/ --output metrics.json`. Commit bản ghi và kết quả.
- [ ] **Bước 3:** Với mỗi lỗi, tìm lỗi bắt đầu ở đâu: đọc trang, trích trường, truy xuất, trả lời, hay chính nhãn sai. Lập bảng số lỗi theo tầng, ít nhất 5 ví dụ có đường dẫn CV.
- [ ] **Bước 4:** Nêu điểm yếu nhất bằng con số và đề xuất 2–3 thí nghiệm. **Dừng để người dùng chọn.**

### Task 12: Thí nghiệm Task 2 trên dev (nhóm C)

**Files:** Modify `ris/config.py`, `ris/evaluation/runner.py` và module của thí nghiệm; Test: thêm vào file test của module đó

| Biến thể | Thay đổi duy nhất | Chọn khi baseline yếu ở |
|---|---|---|
| `section_chunks` | `chunking="section"`, nhận tiêu đề Anh và Việt | Đoạn văn bị cắt vụn |
| `hybrid` | `retrieval="hybrid"`, BM25 + dense, gộp RRF `k=60` | Tên riêng, công nghệ, mã số |
| `tesseract` | `vision="tesseract"` | Đo giá trị của vision so với chi phí |
| `rerank` | `rerank=True` | Trang đúng có trong top 10 nhưng không ở top 5 |

- [ ] **Bước 1:** Với mỗi biến thể được chọn (ít nhất 2): viết test cho hành vi mới, chạy FAIL, viết code, chạy PASS.
- [ ] **Bước 2:** Chạy `eval`. Lập bảng trước/sau gồm metric, chi phí, độ trễ, số câu tốt lên và xấu đi. Giữ cả thí nghiệm không hiệu quả.
- [ ] **Bước 3:** Chọn `FINAL` theo dev, ghi lý do, gắn tag `final-candidate`. Commit.

### Task 13: Dữ liệu đợt 2 và khóa test (nhóm C)

**Điều kiện:** trưa 31/12 đợt 1 đã ổn định. Không thì bỏ qua Bước 1–2 và khóa test ở 12 CV.

- [ ] **Bước 1:** Thêm 16 CV vào `data/resumes/test/`: 5 G + 4 P lấp ngôn ngữ còn thiếu của 9 ô test; 5 R chỉ dùng mẫu `sidebar`, `two_column`; 2 C. Mẫu công khai không được trùng mẫu của dev.
- [ ] **Bước 2 (U6):** Kiểm nhãn 16 CV mới.
- [ ] **Bước 3:** Cập nhật đáp án các câu test loại `multi`, `compare`, `jd` theo đủ 28 CV; người dùng xác nhận.
- [ ] **Bước 4:** Chạy `check_labels.py`, đặt `"test_locked": true`, commit, gắn tag `test-locked`.

### Task 14: Chạy test và kiểm chứng LLM chấm

**Cần:** tag `final-candidate` và `test-locked`.

- [ ] **Bước 1:** Chạy `eval` cho baseline và mọi biến thể trên test, commit bản ghi. Không đổi prompt hay cấu hình sau bước này. Nếu lộ lỗi khiến chương trình dừng, chỉ sửa lỗi đó, chạy lại tất cả và ghi rõ trong báo cáo.
- [ ] **Bước 2:** Chạy `eval --live` một lần, ghi độ lệch so với bản phát lại.
- [ ] **Bước 3 (U7):** Xuất 20 câu, không kèm điểm của LLM, cho người dùng chấm vào `labels/judge_human.jsonl`. Tính độ khớp.
- [ ] **Bước 4 (tùy thời gian và ngân sách):** Trích xuất 30 CV từ tập `test` của resume-parsing-vision, mẫu `sidebar`/`two_column`, báo cáo bảng riêng và để `eval` tái tạo được.

### Task 15: Tài liệu nộp bài

**Files:** Create `REPORT.md`; Modify `README.md`, `AI_USAGE.md`

- [ ] **Bước 1:** `REPORT.md`: kiến trúc và lý do, cách thu thập và gán nhãn, cách tính từng metric, kết quả dev và test, bảng Task 2, ít nhất 5 lỗi, giới hạn. Kiểm tra tối đa 4 trang khi xuất PDF.
- [ ] **Bước 2:** `tests/test_report.py`: mọi số trong các bảng của báo cáo khớp `metrics.json`.
- [ ] **Bước 3:** `README.md`: cài đặt, bốn lệnh, model, chi phí đo được, cách đổi nhà cung cấp, `--live`. `AI_USAGE.md`: công cụ, prompt chính, ít nhất một lần AI sai và cách phát hiện.
- [ ] **Bước 4:** Người dùng đọc lại toàn bộ và hỏi phần chưa rõ. Commit.

### Task 16: Kiểm tra lần cuối và nộp

- [ ] **Bước 1:** Clone từ GitHub sang thư mục mới. Làm đúng README bằng Docker và bằng Python.
- [ ] **Bước 2:** Chạy `extract`, `index`, `ask` trên vài CV ngoài bộ dữ liệu, có một file hỏng. Chạy `eval` không có key và so với `metrics.json`.
- [ ] **Bước 3:** Quét secret và số điện thoại, email thật trong toàn bộ lịch sử Git.
- [ ] **Bước 4:** Đối chiếu từng dòng của đề. Chọn chế độ repo: công khai nếu mọi chủ CV đã đồng ý, ngược lại để riêng tư và mời đội kỹ thuật của công ty.
- [ ] **Bước 5 (U8):** Gửi email trước 9h ngày 1/1/2027.

## Mốc kiểm soát

| Mốc | Phải xong |
|---|---|
| Tối 29/12 | Task 1, 2, 4; công cụ và CV tự sinh của Task 3; U1, U2 |
| Trưa 30/12 | Task 3, 5, 6, 7; U3 |
| Tối 30/12 | Task 8, 9, 10; U4 phần dev; Task 11 |
| Trưa 31/12 | Task 12, 13; U4 phần test; U6 |
| Tối 31/12 | Task 14, 15; U7 |
| 1/1, trước 9h | Task 16; U8 |

**Nếu trễ, cắt theo thứ tự:** kiểm tra phụ 30 CV, đợt 2, thí nghiệm thứ ba. Không cắt: nhãn được kiểm tay, khóa test, kiểm tra bản clone sạch.
