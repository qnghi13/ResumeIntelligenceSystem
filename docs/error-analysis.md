# Error analysis of the baseline on dev

Dev has 12 resumes and 40 questions (36 answerable). For each question, the baseline

1. lets a model turn the question into conditions on the extracted fields, such as
   `certification_year = 2023`; full names are found by code;
2. lets code select the people: those who are named, or those who meet the conditions, at most ten.
   Without conditions, or when nobody meets them, these are the ten most similar to the question;
3. lets a model answer from the extracted fields of these people and the job description;
4. checks in code that every quote is printed in the resume. After two attempts without a real
   quote, the answer becomes a refusal.

The numbers come from `eval --fresh`, which asks every model again. They are the values of `baseline`
in `metrics.json` at commit `4515d30`. The errors of the final system on test are in `REPORT.md`. The earlier run is `metadata_filter` in the `metrics.json` of commit `d82fb9b`; it
is the same system.

An earlier baseline, plain search over 200-word chunks, answered 23 or 24 questions correctly. Its
analysis is this file at commit `d82fb9b`.

## Results

| Metric | Value | Earlier run |
|---|---|---|
| Extraction, micro-F1 | 0.982 | 0.995 |
| Extraction, mean F1 per resume | 0.979 | 0.994 |
| Recall@3, normalized (n = 36) | 0.764 | 0.838 |
| MRR (n = 36) | 0.910 | 0.965 |
| Correct answers (n = 40) | 28 | 32 |
| Partly correct | 8 | 4 |
| Incorrect | 4 | 4 |
| Citation accuracy | 0.949 | 0.970 |
| Quotes found in the resume | 1.000 | 1.000 |
| Correct refusals (n = 4) | 4 | 4 |
| False refusals (n = 36) | 4 | 4 |

Cost: USD 0.0034 per resume and USD 0.0014 per question. Technical errors: none.

| Question type | n | Correct | Earlier run | Recall@3 |
|---|---|---|---|---|
| single | 7 | 6 | 6 | 1.000 |
| compare | 8 | 6 | 5 | 0.896 |
| unanswerable | 4 | 4 | 4 | – |
| jd | 6 | 4 | 5 | 0.667 |
| multi | 15 | 8 | 12 | 0.622 |

Recall@3 and MRR describe the search among the selected people. The search only orders these people;
the passages it finds are not shown to the model.
They were computed from the first 5 chunks. `eval` now takes 10 and also reports recall@10, so later
values of Recall@3 and MRR are not comparable with this table.

## The system is not stable

Six verdicts changed between the two runs, although the temperature is 0. Two causes were found:

- **The model does not always write conditions.** In this run it wrote none for d09, d10, d20, d35
  and d40, which had conditions in the earlier run; for d31 it was the other way round. The answer
  then depends on ten similar people instead of a selection by code. d35 turned partly correct.
- **The vision model skipped every date in the right column of `cv_11`** (a tilted photo). This did
  not happen in the seven earlier runs that were kept. It accounts for 8 of the 12 missing values in
  this run, and it made d32 name a person who has a job.

## Where wrong answers begin

12 questions were not judged fully correct. Each is counted at the first step that went wrong.

| Step | Questions | Which |
|---|---|---|
| Page reading | 1 | d32 |
| Field extraction: the schema has no such field | 1 | d05 |
| Selection: no conditions were written | 2 | d35, d40 |
| Answering: details left out | 4 | d24, d26, d30, d37 |
| Citing: no quote was real, so code refused | 3 | d12, d31, d38 |
| Judging: the answer has everything that was asked | 1 | d28 |

**In both runs, everyone needed was among the selected people** in the questions about all
candidates. With 12 resumes this is easy when no conditions are written, because ten of twelve are
shown. With hundreds it would not be.

### Examples

Files are in `data/resumes/dev/`.

| Question | Resume, page | What happened | Cause |
|---|---|---|---|
| d12 Who started programming earlier? | `cv_01`, p. 1; `cv_02`, p. 1 | Refused. | Citing: asked again with logging, the model was right but quoted `2021-09` from the fields. The resume prints `09/2021`. |
| d38 Who got a certificate in 2023? | `cv_05`, `cv_11`, `cv_12`, p. 1 | Refused. | Citing: the same, with `2023-05` and others. In this run the date of `cv_11` was also lost. |
| d31 Who has the most experience? | `cv_10`, p. 1 and 2 | Refused. | Citing: probably because the total was counted by code and is printed nowhere. Not checked. |
| d05 When does the certificate expire? | `cv_04`, p. 2 | Said that no expiry date is given. | The schema keeps one date per certificate, and the model does not see the resume. |
| d32 Who is not working now? | `cv_11`, p. 1 | Also named cv_11. | Page reading: "02/2022 - nay" was skipped, so no job was current. |
| d35 Who was ever an intern? | `cv_12`, p. 1 | Left out one of three. | Selection: no conditions, so the model had to find them among ten profiles and overlooked one. |
| d40 Who gives no GPA? | `cv_03`, `cv_11`, p. 1 | Added two people. | Selection: the same. In the earlier run, code checked it; one person was added because the grade "Khá" of `cv_09` was not extracted. |
| d30 Who has a TOEIC score? | `cv_02`, `cv_03`, `cv_08`, p. 1 | Named all three without their scores. | Answering: judged partly correct. |

### Extraction

5 false positives and 12 false negatives, with 480 labeled values.

| Resume | Error | Runs (of 2) |
|---|---|---|
| `cv_11` (photo) | All dates missing | 1 |
| `cv_09` (photo) | Grade "Khá" missing | 2 |
| `cv_09` (photo) | Email read wrongly | 1 |
| `cv_12` | IELTS score under "Languages" not taken as a certificate | 2 |
| `cv_02` | Skill group heading taken as a skill | 2 |
| `cv_04` | Program name taken as the issuer of a certificate | 2 |
| `cv_06` | Issuer of a certificate missing | 2 |
| `cv_10` | Wrong end date of a project | 1 |

## Experiments chosen

They were chosen after the earlier run, in which four questions were incorrect (d05, d12, d14, d38).

1. **`full_text`**: also show the whole resumes of the selected people. Dates can then be quoted as
   printed, and facts outside the schema are visible. It can reach all four.
2. **`rerank_full_text`**: the same, but let a model choose five of the ten when no condition decides.
   It addresses long prompts, not a specific error.
3. **`cite_entries`**: the model names the entry that proves the answer, and code quotes the printed
   lines. It can reach three of the four, without more text.
