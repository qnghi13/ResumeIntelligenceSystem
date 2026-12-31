# Resume Intelligence System: report

The system turns resumes (text PDFs, scanned PDFs, photos; English and Vietnamese) into JSON and
answers questions about the candidates, citing the resume and page. All tables come from
`metrics.json`, which `python run.py eval --labels labels/ --output metrics.json` writes. Models do not
repeat themselves exactly, so a new run gives close values, not identical ones.

## 1. Architecture and choices

A language model reads and writes. Code does what must be exact: dates, counting, comparing and
checking quotes. The text model is `openai/gpt-oss-120b`, the vision model `qwen/qwen3.8-27b` (both on
Groq) and the embedding model `multilingual-e5-small` (on the CPU).

### 1.1 Extraction

1. **Read each page.** PDFium takes the text of a PDF page, and code repairs the reading order, such as
   two columns stored row by row. A photo, or a PDF page without usable text or mostly covered by an
   image (a scan), goes to the vision model, which copies the text. If that fails, Tesseract reads it.
2. **Fill the schema.** The text model turns the page text into JSON. Output that does not fit the
   schema is sent back once for repair.
3. **Clean the values.** Code normalizes dates and email addresses, drops a phone number that is not
   one, and removes repeated skills.

### 1.2 Answering

`index` cuts each resume at its entries (a job, a degree, a project) and stores one embedding per piece.
The search only orders candidates.

1. **Understand the question.** Code finds full names in it. The text model turns the rest into
   conditions on the extracted fields, such as "certificate from 2022".
2. **Select at most ten people.** A question about named people takes those people. Otherwise code
   checks the conditions against every record. It takes those who meet them or cannot be ruled out, or,
   if there is no condition or nobody meets it, the ten most similar to the question.
3. **Answer.** The model gets the fields and the whole resumes of these people, and what code has
   counted (companies, years of work). It returns the quotes first, then the answer.
4. **Check the quotes.** Code looks up each quote in its resume and sets the page number. Letters may
   differ slightly, digits may not. A quote that is not found is dropped. If none is left, the model is
   asked once more, and then the answer is a refusal.

**Why.** The vision model reads only scans and photos, because it can miscopy text that is already exact.
Code checks conditions on every record, because a search for a few passages cannot cover a question about
all candidates. Code checks quotes, so a citation never points to text that is not in the resume.

## 2. Data and labels

**Collection.** 24 resumes in English and Vietnamese (text PDFs, scanned PDFs and photos; single-column,
multi-column and designed layouts): my own designs (including two resumes I designed in Word), public
templates, a synthetic public dataset and two real ones, used with permission and with contact details
replaced. Sources and licenses are in `data/SOURCES.md`.

**Labeling.** An AI drafted the labels from the source data and I checked them against the resumes
(`labels/GUIDE.md`). The data is split into 12 resumes for development and 12 for the test, with 40
questions each, 4 of them unanswerable. I tuned on development only, and locked the test split (tag
`test-locked`) before the system first ran on it.

## 3. How the metrics are computed

- **Extraction:** each labeled value is one unit; a wrong value is one false positive and one false
  negative. List entries are paired first. Names, email, phone, dates and GPA must match after
  normalization, other text approximately. F1 is pooled over all values.
- **Recall@K, MRR:** correct (resume, page) pairs in the first K, over the number that could fit there;
  1 / rank of the first correct page. 36 answerable questions, selected people only.
- **Correctness:** `qwen/qwen3.8-27b` judges each answer correct, partial or incorrect.
- **Citation accuracy:** citations whose quote is on the cited page and whose page is a labeled source.
  **Labeled sources cited:** mean share of labeled pages cited.
- **Correct / false refusals:** unanswerable / answerable questions that were refused.

**Validation of the judge.** I graded 20 test answers by hand without seeing the judge's verdicts, and we
agreed on 16. Comparing the other four, I found that three of my own grades were wrong (t15, t25, t27) and
corrected them, which gives 19 of 20. This second number is no longer a blind check.

## 4. Results of the final system

<!-- table: results -->
| Metric | Test | Dev |
| --- | --- | --- |
| Extraction precision / recall / **F1** | 0.973 / 0.959 / 0.966 | 0.992 / 0.985 / 0.989 |
| Mean F1 per resume | 0.967 | 0.988 |
| Recall@1 / @3 / @5 / @10 | 0.806 / 0.843 / 0.880 / 0.880 | 0.917 / 0.903 / 0.963 / 0.963 |
| MRR | 0.863 | 0.951 |
| Answers correct / partial / incorrect | 28 / 11 / 1 | 32 / 7 / 1 |
| Citation accuracy | 0.990 | 0.990 |
| Labeled sources cited | 0.918 | 0.910 |
| Correct refusals | 4 of 4 | 4 of 4 |
| False refusals | 1 of 36 | 1 of 36 |
| USD per resume / per question | 0.0033 / 0.0021 | 0.0033 / 0.0017 |
| Seconds per question, mean / max | 3.0 / 8.5 | 3.1 / 10.2 |
<!-- end -->

Test is the result to trust; dev was used for tuning.

**Extraction by field, test**

<!-- table: fields -->
|  | name | email | phone | education | experience | skills | projects | certifications |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Precision | 0.917 | 0.909 | 1.000 | 0.968 | 0.973 | 0.983 | 1.000 | 0.917 |
| Recall | 0.917 | 0.909 | 1.000 | 0.968 | 0.973 | 0.957 | 1.000 | 0.815 |
| F1 | 0.917 | 0.909 | 1.000 | 0.968 | 0.973 | 0.970 | 1.000 | 0.863 |
<!-- end -->

<!-- table: questions -->
| Question type | Correct, test | Correct, dev | Recall@3, test | MRR, test |
| --- | --- | --- | --- | --- |
| single | 7 of 7 | 7 of 7 | 1.000 | 1.000 |
| multi | 10 of 15 | 11 of 15 | 0.622 | 0.739 |
| compare | 4 of 8 | 7 of 8 | 1.000 | 0.938 |
| jd | 3 of 6 | 3 of 6 | 1.000 | 0.917 |
| unanswerable | 4 of 4 | 4 of 4 | – | – |
<!-- end -->

On test, F1 is 0.997 for text PDFs, 0.955 for scanned PDFs and 0.937 for images. Certifications are the
weakest field.
Search is weakest for questions about all candidates (`multi`).

## 5. Experiments (Task 2)

**Weakest part.** On dev, the baseline answers 26 of 40 questions correctly, 8 partly and 6 incorrectly.

- **Partly correct** answers, with something missing or wrong, are the most common failure: 4 are about
  all candidates, 3 about the job and 1 a comparison.
- **Right answers turn into refusals.** The model sees only the extracted fields, where dates are
  rewritten: a resume prints "09/2021", the field says "2021-09". The model quotes "2021-09", the quote
  check does not find it, and the system refuses.
- **Reading scans and photos** is the other weak point: an error there carries into every later step.

I tested two changes, each against the same baseline and each changing one thing:

| | What the answering model reads | Who reads scans and photos |
| --- | --- | --- |
| **baseline** | Extracted fields of the selected people | Vision model |
| **`full_text`** (handed in) | Extracted fields **and whole resumes** | Vision model |
| **`tesseract`** | Extracted fields | **Tesseract OCR** |

Everything else is the same, including how people are selected.

Dev was used to choose; test was measured once after the choice.

<!-- table: experiments -->
|  | dev: baseline | dev: full_text | dev: tesseract | test: baseline | test: full_text | test: tesseract |
| --- | --- | --- | --- | --- | --- | --- |
| Extraction F1 | 0.989 | 0.989 | 0.951 | 0.966 | 0.966 | 0.952 |
| Recall@3 | 0.903 | 0.903 | 0.875 | 0.829 | 0.843 | 0.893 |
| Correct / partial / incorrect | 26 / 8 / 6 | 32 / 7 / 1 | 22 / 9 / 9 | 28 / 8 / 4 | 28 / 11 / 1 | 29 / 8 / 3 |
| Citation accuracy | 0.966 | 0.990 | 0.963 | 0.989 | 0.990 | 1.000 |
| False refusals | 5 | 1 | 8 | 4 | 1 | 2 |
| USD per resume | 0.0033 | 0.0033 | 0.0013 | 0.0033 | 0.0033 | 0.0011 |
| USD per question | 0.0013 | 0.0017 | 0.0014 | 0.0016 | 0.0021 | 0.0014 |
| Seconds per resume | 28.9 | 28.9 | 5.0 | 40.4 | 40.4 | 4.0 |
| Seconds per question | 2.8 | 3.1 | 3.3 | 2.6 | 3.0 | 2.4 |
<!-- end -->

- **`full_text` helped.** On dev it answers 32 questions correctly against 26, because dates can be quoted
  as printed and facts outside the schema are visible. On test the correct answers stay at 28, but wrong
  answers and false refusals both fall from 4 to 1, for about 0.0005 USD more per question.
- **`tesseract` did not help.** Extraction F1 falls on dev and test, mainly from lost Vietnamese accents
  and skipped parts of photos. It is cheaper and faster, and answers one more test question correctly,
  but that is within the noise.

Seconds per resume depend heavily on the API service: with the vision model, 29 to 40 on average and at most
230.

## 6. Error analysis

The table shows the clearest failures. Files are in `data/resumes/test/`.

| Question | Resume | What happened | Cause |
|---|---|---|---|
| t14 Who graduated more recently? | `cv_20.jpg` | Right person, wrong year: 2026 | **Reading.** The page says "2022 - 2024". The vision model wrote 2026, and the quote check cannot notice, because it compares with that same text |
| Extraction of a name | `cv_16.pdf` | "Tuần" became "TUẤN" | **Reading.** One wrong accent makes the name wrong |
| t40 Who lists no certificate? | `cv_16.pdf` | Adds a person with TOEIC 810 | **Extraction.** The score stands beside "English" under skills and was not taken as a certificate |
| t36 Who studied outside Vietnam? | `cv_15.pdf`, `cv_24.jpg` | Two of four people missing | **Retrieval.** No condition was written, and these two were not among the ten most similar |
| t32 Who has no current job? | `cv_16.pdf` | Leaves out a student without any job | **Retrieval.** The condition "a job that is not current" needs a job |
| t37 Who worked at only one company? | `cv_20.jpg` | One of three missing | **Answering.** The model was shown this person and overlooked them |
| t25 Compare the testing experience | `cv_23.pdf`, `cv_24.jpg` | Right person, wrong years: about 4 and 1.5 instead of 6 and 2 | **Answering.** The model was given the counted years of work and did not use them |

## 7. Limitations

- **At most ten people are read per question.** If no condition was written, the others are ignored. This
  already cost t36 with 12 resumes and will matter more with 30 or more.
- **Reading errors are invisible to the quote check** for scans and photos.
- **The sets are small.** With 40 questions, one answer is 2.5 points. On dev, a few verdicts change between
  two runs of the same system.
- **Narrow scope.** Only English and Vietnamese, and only the Groq models, were tested. The vision model is
  a preview.

## 8. Cost

A resume costs about 0.0033 USD and a question 0.0021 USD: about **0.10 USD for 30 resumes**, plus 0.10 USD
for 50 questions.
