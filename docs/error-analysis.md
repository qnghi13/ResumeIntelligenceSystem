# Error analysis of the baseline on dev

Dev has 12 resumes and 40 questions (36 answerable). The baseline (tag `baseline`) searches with the
question itself, sends the 5 best chunks of 200 words and the job description to the model, and
checks every quote in code. If the question contains a full name, only that person's resume is
searched.

`metrics.json` holds run 1 of three runs with `eval --fresh`. Each run asked every model again.

## Results

| Metric | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Extraction, micro-F1 | 0.990 | 0.989 | 0.991 |
| Extraction, mean F1 per resume | 0.986 | 0.985 | 0.991 |
| Recall@3, normalized (n = 36) | 0.713 | 0.713 | 0.713 |
| MRR (n = 36) | 0.822 | 0.822 | 0.822 |
| Correct answers (n = 40) | 23 | 24 | 24 |
| Partly correct | 13 | 12 | 12 |
| Incorrect | 4 | 4 | 4 |
| Citation accuracy | 0.930 | 0.914 | 0.925 |
| Quotes found in the resume | 1.000 | 1.000 | 1.000 |
| Correct refusals (n = 4) | 4 | 4 | 4 |
| False refusals (n = 36) | 3 | 3 | 3 |

Cost: about USD 0.0034 per resume and USD 0.0007 per question. Technical errors: none.

One verdict changed between the runs (d31). A variant that gains or loses one question is therefore
not a real difference.

| Question type | n | Correct (runs 1 / 2 / 3) | Recall@3 |
|---|---|---|---|
| single | 7 | 7 / 7 / 7 | 1.000 |
| compare | 8 | 7 / 7 / 7 | 1.000 |
| unanswerable | 4 | 4 / 4 / 4 | – |
| jd | 6 | 3 / 3 / 3 | 0.667 |
| multi | 15 | 2 / 3 / 3 | 0.444 |

## Where wrong answers begin

17 questions were not fully correct in at least one run. Each is counted at the first step that went
wrong.

| Step | Questions | Which |
|---|---|---|
| Page reading | 0 | |
| Field extraction | 0 | the baseline does not answer from the extracted fields |
| Search: needed text not in the prompt | 15 | d08, d09, d11, d15, d26, d30, d31, d32, d34 to d40 |
| Answering: text was in the prompt | 2 | d24, d28 |
| Wrong label | 0 | |

**The weakest part is questions about all candidates.** The search brings every needed page for only
3 of the 15 `multi` questions. The model then answers from what it sees, and nothing tells it that
other candidates were left out.

### Examples

Files are in `data/resumes/dev/`. Ranks are those of the best chunk of the page, among all 29 chunks.

| Question | Resume, page | What happened | Cause |
|---|---|---|---|
| d15 Best match for the job? | `cv_01`, p. 1 | Named cv_10. No chunk of cv_01, the right person, was in the prompt. | Search: "best match for the job description" resembles no resume text. Its best chunk ranked 6th. |
| d37 Who worked at 3 or more companies? | `cv_10`, p. 1 and 2 | Said that nobody did. | Search: ranks 16 and 17. Counting needs every resume. |
| d39 Who graduated before 2015? | `cv_06`, p. 1; `cv_10`, p. 2 | Said that nobody did. | Search: ranks 18 and 29. Embeddings do not compare dates. |
| d32 Who is not working now? | `cv_12`, p. 1 | Named cv_05, who has a job. | Search: rank 14. The chunk of cv_05 in the prompt held only the earlier job. |
| d09 Who lists Python? | `cv_02`, p. 1; `cv_10`, p. 2; `cv_11`, p. 1 | Named 2 or 3 of 5 people. | Search: ranks 9, 6 and 7. Five chunks cannot hold five people reliably. |
| d31 Who has the most experience? | `cv_10`, p. 2 | Right person, but "12.5 years" instead of about 18 in run 1. | Search: page 2 was found, but not the chunk with the first job. Page-level recall hides this. |
| d24 What do two educations have in common? | `cv_04`, p. 1; `cv_07`, p. 1 | Left out the second shared degree. | Answering: both degrees were in the prompt. |
| d28 Which nice-to-have points are met? | `cv_02`, p. 1 | Left out the degree. | Answering: the degree was in the prompt. |

### Answers in the wrong language

8 or 9 of the 20 Vietnamese questions were answered in English, for example d18, d20, d22, d25 and
d37 in every run. The judge ignores language, so the scores above do not show it. The baseline asks
the model to use the language of the question, and the model often does not.

### Marked as unanswerable by mistake

d23 (compare two GPAs, one of which is not printed) gets the right text in every run, but
`answerable` is false, so its citation is dropped. It is the third false refusal, next to d37 and
d39.

### Extraction

3 to 4 false positives and 6 to 7 false negatives per run, with 480 labeled values.

| Resume | Error | Runs |
|---|---|---|
| `cv_12` | IELTS score under "Languages" not taken as a certificate | 3 of 3 |
| `cv_02` | Skill group heading taken as a skill | 3 of 3 |
| `cv_02` | TOEIC score not taken as a certificate | 2 of 3 |
| `cv_04` | Program name taken as the issuer of a certificate | 3 of 3 |
| `cv_06` | Issuer of a certificate missing | 3 of 3 |
| `cv_09` (photo) | Grade "Khá" missing | 3 of 3 |
| `cv_09` (photo) | Email read wrongly | 2 of 3 |
| `cv_08` (photo) | Two skills on one line not separated | 2 of 3 |
| `cv_10` | Two project descriptions missing | 1 of 3 |

## Would a better search be enough?

Simulated on the index of run 1, without model calls: the number of questions for which every needed
page is among the first k chunks. These numbers do not come from `eval`; they only guide the choice
of experiments.

| Search | multi, k = 5 | multi, k = 10 | compare, k = 5 |
|---|---|---|---|
| 200-word chunks, dense (baseline) | 3/15 | 6/15 | 8/8 |
| 200-word chunks, BM25 and dense | 5/15 | 5/15 | 8/8 |
| One chunk per JSON entry, dense | 4/15 | 5/15 | 6/8 |
| One chunk per JSON entry, BM25 and dense | 5/15 | 8/15 | 3/8 |

No search reaches more than 8 of 15. For 10 of the 15 search failures, the best chunk of a needed page ranks
11th or lower, so a reranker over the first 10 results could not find it either.

## Proposed experiments

1. **`table`**: add the extracted fields of every candidate to the prompt. It does not depend on the
   search, so it can reach all 15 search failures. Risk: the model overlooks people in a long table.
2. **`section_chunks`**: one chunk per JSON entry, with the original resume text. The simulation
   predicts little gain for `multi` and a loss for `compare`.
3. **`groups`**: read the fields of all candidates four at a time, then answer from those who match.
   It addresses the risk of experiment 1. The alternative is `hybrid`, which is cheaper but can help
   only a few questions.
