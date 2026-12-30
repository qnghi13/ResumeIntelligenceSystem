# Resume Intelligence System: report

The system turns resumes (text PDFs, scanned PDFs, photos; English and Vietnamese) into JSON and
answers questions about the candidates, citing the resume and page. All tables come from
`metrics.json`, which `python run.py eval --labels labels/ --output metrics.json` writes. Models do not
repeat themselves exactly, so a new run gives close values, not identical ones.

## 1. Architecture and choices

**Extraction.** PDFium reads pages that contain text. Scanned pages and photos go to a vision model
(`qwen/qwen3.8-27b`) that copies the text, with Tesseract as the fallback. A language model
(`openai/gpt-oss-120b`) then fills the JSON schema, and code normalizes dates, email and phone. We do
not send every page to the vision model, because it can miscopy a page whose text is already exact.

**Answering.** (1) A model call turns the question into conditions on the extracted fields, such as
"certificate from 2022"; full names are matched by code. (2) Code selects at most ten people: those who
are named or who meet the conditions, otherwise the ten most similar to the question by embedding
(`multilingual-e5-small`, on the CPU). (3) The model answers from their fields and whole resumes.
(4) Code looks up every quote and its page. A quote that is not in the resume is dropped; if none is
left after a second try, the answer is a refusal. Conditions suit questions about all candidates, which
a plain search for a few passages cannot cover.

The text of a resume is treated as data: instructions hidden in it are not followed in our tests.

## 2. Data and labels

There are 24 resumes: 9 generated from our own designs, 6 public templates filled with fictional people,
5 from a synthetic public dataset (CC BY 4.0), 2 designed by the author and 2 real ones, used with
permission and with contact details replaced. They cover 10 text PDFs, 6 scanned PDFs and 8 images;
10 single-column, 8 multi-column and 6 designed layouts; 12 in English, 11 in Vietnamese, 1 mixed.
Five were printed and photographed by hand. Links and licenses are in `data/SOURCES.md`.

They are split into 12 for development (dev) and 12 for the test, never with the same design in both.
Each split has 40 questions, 4 of them unanswerable. Labels were drafted by an AI from the source data
and corrected by the author against each resume (`labels/GUIDE.md`). The last 20 test questions
(t21 to t40) were compared with the resumes by the AI; the author's own check of them is not recorded.
Prompts and settings were tuned on dev only. The test split was locked (tag `test-locked`) before the
system first ran on it, and no prompt or setting was changed afterwards.

## 3. How the metrics are computed

- **Extraction:** every labeled value is one unit; a wrong value is one false positive and one false
  negative. List entries are paired with labeled entries first. Names, email, phone, dates and GPA must
  match after normalization, other text approximately. F1 is pooled over all values.
- **Recall@K:** correct (resume, page) pairs among the first K, divided by the number that could fit
  there. **MRR:** mean of 1 / rank of the first correct page. Both use the 36 answerable questions and
  rank only the selected people. Most resumes have one page, so this is close to finding the right
  resume.
- **Correctness:** a judge model, `qwen/qwen3.8-27b`, compares the answer with the expected one: correct,
  partial (something missing or wrong) or incorrect.
- **Citation accuracy:** share of citations whose quote is printed on the cited page and whose page is a
  labeled source. **Labeled sources cited:** mean share of the labeled pages that were cited.
- **Correct refusals:** unanswerable questions that were refused. **False refusals:** answerable ones
  that were refused. A technical error counts as wrong; there were none.

**Validation of the judge.** The author graded 20 test answers without seeing the judge's verdicts: every
second question, taken in turn from the final system and the baseline.

<!-- table: judge -->
| Answers graded by both | Same verdict | Cohen's kappa |
| --- | --- | --- |
| 20 | 16 of 20 | 0.28 |
<!-- end -->

In all four disagreements (t13, t15, t25, t27) the judge was stricter. Kappa is low partly because the
author found 19 of 20 correct, so agreement by chance is high. The judge is also not fully consistent: in
t30 it accepted the same three scores from one variant and not from another. Differences of one or two
questions therefore mean nothing.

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

Test is the result to trust; dev was used for tuning. Every remaining quote is printed in the resume,
because code removes the others.

**Extraction by field, test**

<!-- table: fields -->
|  | name | email | phone | education | experience | skills | projects | certifications |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Precision | 0.917 | 0.909 | 1.000 | 0.968 | 0.973 | 0.983 | 1.000 | 0.917 |
| Recall | 0.917 | 0.909 | 1.000 | 0.968 | 0.973 | 0.957 | 1.000 | 0.815 |
| F1 | 0.917 | 0.909 | 1.000 | 0.968 | 0.973 | 0.970 | 1.000 | 0.863 |
<!-- end -->

<!-- table: groups -->
| F1 (resumes) | text pdf | scanned pdf | image | single column | multi column | designed | vi | en | mixed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Test | 0.997 (5) | 0.955 (3) | 0.937 (4) | 0.970 (5) | 0.980 (4) | 0.937 (3) | 0.963 (5) | 0.966 (6) | 0.986 (1) |
| Dev | 0.987 (5) | 0.992 (3) | 0.988 (4) | 0.992 (5) | 0.989 (4) | 0.977 (3) | 0.987 (6) | 0.989 (6) | – |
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

Text PDFs are read almost perfectly; scans and photos are weaker. Certifications are the weakest field.
Search is weakest for questions about all candidates (`multi`).

## 5. Experiments (Task 2)

**Weakest part.** On dev, the baseline answers 6 of 7 questions about one person, but only 9 of 15 about
all candidates and 4 of 8 comparisons. It sees only extracted fields, where dates are rewritten
(`2023-05`). It then quotes a date that is not printed that way, code rejects the quote, and a right
answer becomes a refusal. The second weak point is the reading of scans, on which everything depends.

Each variant changes one setting of the baseline; `rerank_full_text` changes one of `full_text`.

- **`full_text`**: the model also gets the whole resumes of the selected people.
- **`tesseract`**: OCR instead of the vision model for scanned pages and photos.
- **`cite_entries`**: the model names the extracted entry that proves the answer; code finds its lines.
- **`rerank_full_text`**: a model keeps five of the ten people when no condition decides.

**Dev, used to choose**

<!-- table: experiments_dev -->
|  | baseline | full_text | tesseract | cite_entries | rerank_full_text |
| --- | --- | --- | --- | --- | --- |
| Extraction F1 | 0.989 | 0.989 | 0.951 | 0.989 | 0.989 |
| Extraction F1, scans / images | 0.992 / 0.988 | 0.992 / 0.988 | 0.959 / 0.878 | 0.992 / 0.988 | 0.992 / 0.988 |
| Recall@3 | 0.903 | 0.903 | 0.875 | 0.903 | 0.903 |
| MRR | 0.951 | 0.951 | 0.928 | 0.951 | 0.951 |
| Correct / partial / incorrect | 26 / 8 / 6 | 32 / 7 / 1 | 22 / 9 / 9 | 30 / 8 / 2 | 33 / 6 / 1 |
| Better / worse than baseline | 0 / 0 | 7 / 1 | 3 / 7 | 5 / 1 | 8 / 1 |
| Citation accuracy | 0.966 | 0.990 | 0.963 | 0.978 | 0.990 |
| Labeled sources cited | 0.774 | 0.910 | 0.682 | 0.889 | 0.919 |
| False refusals | 5 | 1 | 8 | 1 | 1 |
| USD per resume | 0.0033 | 0.0033 | 0.0013 | 0.0033 | 0.0033 |
| USD per question | 0.0013 | 0.0017 | 0.0014 | 0.0014 | 0.0018 |
| Seconds per resume | 28.9 | 28.9 | 5.0 | 28.9 | 28.9 |
| Seconds per question | 2.8 | 3.1 | 3.3 | 2.9 | 3.0 |
<!-- end -->

**Test, measured once after the choice**

<!-- table: experiments_test -->
|  | baseline | full_text | tesseract | cite_entries | rerank_full_text |
| --- | --- | --- | --- | --- | --- |
| Extraction F1 | 0.966 | 0.966 | 0.952 | 0.966 | 0.966 |
| Extraction F1, scans / images | 0.955 / 0.937 | 0.955 / 0.937 | 0.896 / 0.945 | 0.955 / 0.937 | 0.955 / 0.937 |
| Recall@3 | 0.829 | 0.843 | 0.893 | 0.843 | 0.861 |
| MRR | 0.863 | 0.863 | 0.893 | 0.863 | 0.866 |
| Correct / partial / incorrect | 28 / 8 / 4 | 28 / 11 / 1 | 29 / 8 / 3 | 28 / 8 / 4 | 29 / 10 / 1 |
| Better / worse than baseline | 0 / 0 | 4 / 3 | 4 / 2 | 3 / 4 | 4 / 3 |
| Citation accuracy | 0.989 | 0.990 | 1.000 | 0.990 | 0.989 |
| Labeled sources cited | 0.834 | 0.918 | 0.873 | 0.906 | 0.923 |
| False refusals | 4 | 1 | 2 | 2 | 1 |
| USD per resume | 0.0033 | 0.0033 | 0.0011 | 0.0033 | 0.0033 |
| USD per question | 0.0016 | 0.0021 | 0.0014 | 0.0015 | 0.0020 |
| Seconds per resume | 40.4 | 40.4 | 4.0 | 40.4 | 40.4 |
| Seconds per question | 2.6 | 3.0 | 2.4 | 2.5 | 3.0 |
<!-- end -->

- **`full_text` was chosen on dev** and was better than the baseline there in all three runs we made
  (31, 34 and 32 correct against 28, 29 and 26; see `docs/experiments.md`). Dates can be quoted as
  printed, and facts outside the schema become visible. **On test it did not give more fully correct
  answers.** It did turn wrong answers and refusals into partly correct ones and cited more of the
  sources, for about 0.0005 USD more per question.
- **`tesseract` reads worse and costs a third.** It loses Vietnamese accents and skips whole regions of
  photos and colored layouts: only 8 of 12 names on test are right, against 11. On dev the errors reach
  the answers. On test they do not, and on the four test images it is even slightly better, because the
  vision model misread a year (`cv_20`) and a school ("Cole" became "Code" in `cv_21`). We keep the vision model for its better F1 in
  both splits, but the advantage is smaller than dev suggested.
- **`cite_entries`** repairs rejected quotes on dev, but cannot show what the schema lacks. On test it
  changes nothing overall.
- **`rerank_full_text`** is within one question of `full_text` in both splits. With 12 resumes there is
  little to rerank.

Seconds per resume with the vision model varied between 20 and 230 in this run and were 3 to 4 for some
photos in an earlier one, so they say more about the service than about the method.

## 6. Error analysis

Of 40 test answers of the final system, 12 were not judged fully correct. By the first step that failed:
page reading 1, extraction 1, selection of people 2, answering 4, and 4 where we find no wrong fact and
the judge was strict (t13, t15, t25, t30). Files are in `data/resumes/test/`.

| Question | Resume | What happened | Cause |
|---|---|---|---|
| t14 Who graduated more recently? | `cv_20.jpg` | Right person, wrong year: 2026 | **Reading.** The page says "2022 - 2024". The vision model wrote 2026, and the quote check cannot notice, because it compares with that same text |
| t40 Who lists no certificate? | `cv_16.pdf` | Adds a person with TOEIC 810 | **Extraction.** The score stands beside "English" under skills and was not taken as a certificate |
| t36 Who studied outside Vietnam? | `cv_15.pdf`, `cv_24.jpg` | Two of four people missing | **Selection.** No condition was written, and these two were not among the ten most similar |
| t32 Who has no current job? | `cv_16.pdf` | Leaves out a student without any job | **Selection.** The condition "a job that is not current" needs a job |
| t27 Who fits the job better? | `cv_21.jpg`, `cv_22.pdf` | Picks the wrong person | **Answering.** A year of assembling computers was counted as the required backend experience |
| t37 Who worked at only one company? | `cv_20.jpg` | One of three missing | **Answering.** The model was shown this person and overlooked them |
| t24 Which technologies do both know? | `cv_13.pdf` | Adds Git | **Answering.** Only one of the two lists Git |
| t16 Are the must-haves met? | `cv_14.pdf` | Does not mention code review | **Answering.** A missing requirement was not reported |
| Extraction of a name | `cv_16.pdf` | "Tuần" became "TUẤN" | **Reading.** One wrong accent makes the name wrong |

The dev errors of the baseline are in `docs/error-analysis.md`.

## 7. Limitations

- **At most ten people are read per question.** If no condition was written, the others are ignored. This
  already cost t36 with 12 resumes and will matter more with 30 or more. We knew it before the
  test, and chose to hand in the version we had measured on dev instead of changing it at the end.
- **Reading errors are invisible to the quote check** for scans and photos.
- **The sets are small.** With 40 questions, one answer is 2.5 points. On dev, about five verdicts change
  between two runs of the same system.
- **The judge** agrees with one person on 16 of 20 answers. That person is also the author.
- Only English and Vietnamese, and only the Groq models, were tested. The vision model is a preview.

## 8. Cost

A resume costs about 0.0033 USD and a question 0.0021 USD: about **0.10 USD for 30 resumes**, plus 0.10 USD
for 50 questions. One complete `eval` (five variants, both splits) cost 0.70 USD.
