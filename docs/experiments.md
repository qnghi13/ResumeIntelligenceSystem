# Task 2 experiments on dev

> These are the working notes of the experiments, with the numbers of the runs in which decisions were
> made. The final numbers, on dev and test, are in `REPORT.md` and `metrics.json`.

The two main experiments are `full_text` (how the answer is written) and `tesseract` (how scanned pages
are read). Both change one setting of the same baseline; see "Vision model or OCR" for the second.

There were two rounds. The first one started from plain search and compared four other ways to answer.
One of them, `metadata_filter`, was then made the baseline of Task 1, because it sends a fixed number
of people to the model however many resumes there are. The second round improves this baseline.
Numbers of different runs should not be compared: see "The system is not stable" in
`error-analysis.md`.

## Second round: from the metadata filter

| Variant | Change |
|---|---|
| `full_text` | The model also gets the whole text of the selected people |
| `rerank_full_text` | `full_text`, and a model chooses five of the ten people when no condition decides. Everyone who meets the conditions stays |
| `cite_entries` | The model names the extracted entry that proves the answer; code quotes its printed lines when the value itself is not printed |

40 questions, one `eval --fresh` run, from `metrics.json` at commit `4515d30`. All four share the extracted records and the
conditions, so a difference comes from the changed setting or from the answering model's variation.

| | baseline | full_text | rerank_full_text | cite_entries |
|---|---|---|---|---|
| Correct | 28 | 31 | **32** | 27 |
| Partly correct | 8 | 8 | 7 | 11 |
| Incorrect | 4 | 1 | 1 | 2 |
| Correct, `single` (n = 7) | 6 | 7 | 7 | 6 |
| Correct, `multi` (n = 15) | 8 | 10 | 11 | 7 |
| Correct, `compare` (n = 8) | 6 | 6 | 6 | 7 |
| Correct, `jd` (n = 6) | 4 | 4 | 4 | 3 |
| Correct, `unanswerable` (n = 4) | 4 | 4 | 4 | 4 |
| Better / worse than baseline | – | 6 / 2 | 6 / 1 | 2 / 2 |
| Citation accuracy | 0.949 | 0.980 | 0.990 | 0.943 |
| Share of labeled sources cited | 0.821 | 0.916 | 0.918 | 0.861 |
| Needed pages shown to the model | 0.000 | 1.000 | 0.975 | 0.000 |
| False refusals (n = 36) | 4 | 0 | 0 | 2 |
| USD per question | 0.0014 | 0.0018 | 0.0018 | 0.0014 |
| Seconds per question, mean / max | 2.5 / 9.9 | 2.9 / 11.6 | 2.8 / 9.9 | 2.3 / 6.8 |

### Why

- **`full_text` helps.** All four false refusals are gone, because the model can quote a date as it is
  printed. d05 is correct: the expiry date is in the text but not in the schema. It costs 0.0004 USD
  more per question. One answer got worse for a real reason: in d25 the model counted a job at an
  airport as accounting. The other one, d09, only names a person twice.
- **`rerank_full_text` shows no clear gain.** It differs from `full_text` in one verdict, d09. It
  narrowed the people in 9 questions and dropped somebody who was needed in 3 of them (d26, d35, d40).
  d35 and d40 ask for a list, but no conditions were written, so the rule took them for questions that
  need judgement. Dev has too few resumes to show a benefit.
- **`cite_entries` does not help overall.** It repairs d12 and turns d38 partly correct, but it cannot
  show facts outside the schema (d05), and d31 is still refused. d09 and d27 got worse.

**Chosen: `full_text`.** It gains the most from one simple change. `rerank_full_text` is one question
better, which is within the variation between runs, and it can drop people who belong in the answer.

### What `full_text` still gets wrong

| Question | Problem |
|---|---|
| d09 | Right people, one of them named twice |
| d24 | Leaves out that both degrees are in the same field and year |
| d25 | Takes a job at an airport for accounting |
| d26 | Leaves out cv_10, whose titles do not say "backend" |
| d28 | Leaves out the degree |
| d35 | No conditions were written; names one of three people |
| d37 | Right person without the three companies |
| d38 | Leaves out cv_11, whose date was lost when the photo was read |
| d40 | No conditions were written; adds cv_11 |

## Vision model or OCR

| Variant | Change |
|---|---|
| `tesseract` | Scanned pages and photos are read by Tesseract (`eng+vie`) instead of the vision model |

A separate run with new model answers for the baseline, `full_text` and `tesseract`, on the same 12
resumes and 40 questions. It was not committed; the final `metrics.json` measures all five variants
again. No page of the baseline fell back to Tesseract. The five resumes that are text PDFs
are read the same way in all three.

| | baseline | full_text | tesseract |
|---|---|---|---|
| Extraction F1, all resumes (n = 12) | 0.991 | 0.991 | 0.952 |
| Extraction F1, scanned PDFs (n = 3) | 0.992 | 0.992 | 0.963 |
| Extraction F1, photos and images (n = 4) | 0.984 | 0.984 | 0.865 |
| Names read correctly (n = 12) | 12 | 12 | 9 |
| Correct | 29 | **34** | 25 |
| Partly correct | 7 | 6 | 8 |
| Incorrect | 4 | 0 | 7 |
| Better / worse than baseline | – | 5 / 0 | 1 / 5 |
| Recall@3 | 0.889 | 0.889 | 0.866 |
| Recall@10 | 0.944 | 0.944 | 0.910 |
| MRR | 0.965 | 0.965 | 0.933 |
| Citation accuracy | 0.979 | 0.968 | 0.975 |
| Share of labeled sources cited | 0.798 | 0.909 | 0.738 |
| False refusals (n = 36) | 3 | 0 | 5 |
| USD per resume, scans and images only (n = 7) | 0.0048 | 0.0048 | 0.0012 |
| USD per question | 0.0014 | 0.0019 | 0.0013 |
| Seconds per question, mean / max | 2.1 / 5.8 | 2.5 / 5.5 | 2.2 / 12.1 |

The time per resume is not compared, because the connection failed several times while the baseline
was reading its pages. For the three images read without a failure (`cv_08`, `cv_09`, `cv_11`), the whole
extraction took 3 to 4 seconds with the vision model and 3 to 6 with Tesseract.

### Why

- **`tesseract` hurts most on photos and colored layouts.** It skipped the header of `cv_08` with the
  name, email and phone, all dates beside the headings of `cv_09`, and part of the skills of `cv_06`.
- **It loses Vietnamese accents**: "Trần Thị Bích Ngọc" became "Tran Thị Bích Ngoc".
- **The errors reach the answers.** Without the name, the person of `cv_08` is not found (d25). Without
  dates, the nurse of `cv_09` has no current job (d10, d21, d32). d38 was refused; the cause was not
  checked, and the baseline refused the same question in an earlier run.
- **It is not worse everywhere.** It read the grade "Khá" of `cv_09`, which the vision model misses, so
  d40 is correct. On the clean scans `cv_04` and `cv_05` it is close to the vision model.
- **It saves little.** The vision model adds about USD 0.0036 per scanned resume, or 0.11 for 30.

**Chosen: the vision model.** Tesseract stays as the fallback when the model cannot be reached.

`full_text` gained in both runs, 28 to 31 and 29 to 34, and removed all false refusals both times. In the
final run it gained again on dev, 26 to 32, with one false refusal left.

## First round: from plain search

The first baseline was plain search over 200-word chunks. Its weakest part is questions about all candidates: 3 of 15 are answered correctly,
because five search results do not cover everyone (see `error-analysis.md` at commit `d82fb9b`). The first
three variants change one setting of the baseline each. `metadata_filter` is a different way to answer
and changes several. All five were measured in the same `eval --fresh` run and share its extracted
records, so a difference comes from the changed settings or from the models' own variation.

| Variant | Change |
|---|---|
| `table` | Questions about several people also get the extracted fields of every candidate, in one table |
| `section_chunks` | One chunk per entry of the extracted record, with the original text, instead of 200 words |
| `groups` | The model first screens the extracted fields of all candidates, four at a time; the answer is written from the search results, the findings and the fields of those who match |
| `metadata_filter` | The model turns the question into conditions on the extracted fields; code selects at most ten people; the answer is written from their fields and the job description, without original text |

In `table` and `groups`, a question with exactly one full name gets only the search results.

### Before and after, first round

40 questions, from the latest run in `metrics.json` at commit `d82fb9b`. The first row also gives the two earlier runs.

| | baseline | table | section_chunks | groups | metadata_filter |
|---|---|---|---|---|---|
| Correct, runs 1 / 2 / 3 | 23 / 24 / 23 | 30 / 28 / 28 | – / 20 / 19 | **34 / 34 / 35** | – / – / 32 |
| Partly correct | 12 | 11 | 12 | 5 | 4 |
| Incorrect | 5 | 1 | 9 | 0 | 4 |
| Correct, `single` (n = 7) | 7 | 7 | 7 | 7 | 6 |
| Correct, `multi` (n = 15) | 3 | 7 | 3 | **12** | **12** |
| Correct, `compare` (n = 8) | 6 | 7 | 3 | 7 | 5 |
| Correct, `jd` (n = 6) | 3 | 3 | 2 | 5 | 5 |
| Correct, `unanswerable` (n = 4) | 4 | 4 | 4 | 4 | 4 |
| Better / worse than baseline | – | 8 / 1 | 3 / 7 | 14 / 0 | 13 / 4 |
| Recall@3 | 0.713 | 0.713 | 0.708 | 0.713 | 0.838 |
| MRR | 0.822 | 0.822 | 0.854 | 0.822 | 0.965 |
| Citation accuracy | 0.917 | 0.968 | 0.982 | 0.952 | 0.970 |
| Share of labeled sources cited | 0.701 | 0.839 | 0.600 | 0.925 | 0.835 |
| False refusals (n = 36) | 2 | 2 | 8 | 0 | 4 |
| USD per question | 0.0007 | 0.0015 | 0.0005 | 0.0022 | 0.0013 |
| Seconds per question, mean / max | 1.0 / 2.1 | 1.6 / 6.8 | 0.8 / 1.8 | 2.9 / 10.2 | 14.0 / 69.3 |

`section_chunks` has no value for run 1: some of its chunks began at the wrong line (18 correct). The
cuts were fixed before run 2. `metadata_filter` was added for run 3, so its variation between runs is
not known. "Better" and "worse" count changes between incorrect, partly correct and correct.

Between two runs, 1 verdict moves for the baseline, 4 to 6 for `table` and 1 to 3 for `groups`.
`groups` beats `table` by 4, 6 and 7 questions.

The times include waiting and retrying when the API is busy or the connection fails. The time of
`metadata_filter` is probably inflated by this; it was not investigated.

### Why, first round

- **`table` helps.** The model sees everyone, so it no longer depends on the search for questions such
  as "who graduated before 2015?" (d39). But it overlooks people in a table of 20,000 characters: in
  all three runs it missed someone in d30, d34, d35 and d38 although the table lists them.
- **`groups` helps most.** Each call reads four people and must return a finding for every one of them,
  so nobody can be skipped silently. d34, d35 and d38 are correct in all three runs. It costs three times
  as much per question as the baseline and takes about two seconds longer.
- **`section_chunks` hurts.** Its chunks are short, so five of them hold much less text (829 against
  2,957 characters on average, before the fix). Every chunk also starts with the candidate's name; in a
  comparison, all five can come from one person (d12, d14, d25). Five results were kept so that only
  one setting changed. A larger number might help, but was not tested.

- **`metadata_filter` finds the right people, then loses answers for lack of original text.** It equals
  `groups` on `multi` at 60% of its cost. It is worse than the baseline on four questions:
  - d12, d14, d38: asked again with logging, the model answered all three correctly but quoted dates
    from the fields, such as `2023-05`. The resume prints them differently, so code rejected every
    quote twice and returned a refusal. The prompt forbids quoting dates; the model did it anyway.
  - d05: asks for an expiry date, which the extraction schema does not have.

### What `groups` still gets wrong

| Question | Problem |
|---|---|
| d24 | Leaves out that both degrees are in the same field and year |
| d28 | All four points are given; the judge says partly correct |
| d30 | Missed one of three people with a TOEIC score, in one run of three |
| d32 | Names cv_05 as not working, although its record has a current job |
| d37 | Gives the right name without the three companies; the judge says partly correct |
| d40 | Adds cv_09, whose grade was lost in extraction, and once cv_12 |

## Limits

- `rerank_full_text`, `cite_entries` and `tesseract` were measured once, `full_text` twice. Between
  two runs, five or six verdicts of the baseline changed.
- Only seven dev resumes are scans or images, so the size of the loss with `tesseract` is uncertain.
- Dev was used to find the weakness and to compare the variants, so these numbers are optimistic. The
  locked test set gives the final ones.
- `groups` reads everyone's fields for each question about several people, so its cost and time grow
  with the number of resumes. It suits dozens of resumes, not thousands.
- The metadata filter sends at most ten people however many there are, so it is the way to scale. With
  12 resumes on dev, this advantage could not be measured. In its only run together with `groups`, it
  had 32 correct answers and `groups` 35.
